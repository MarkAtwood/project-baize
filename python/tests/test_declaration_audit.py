"""Catalog-wide checks that hidden state is declared, not just described.

Four definitions were found to have had their hidden state simplified away:
Settlers of Catan had no development cards, Ticket to Ride no destination
tickets, Risk no territory cards, and Stratego nothing hidden at all --
while all four declared themselves games of imperfect information. Four
more used `hidden` for a zone one player can see, which maps to a
different obligation: state nobody holds needs no delivery, state one
player holds is a commitment they must later open.

Both faults share a cause. A zone declaration is checked by the schema
and a note is checked by nobody, so hidden state that is awkward to
declare ends up in prose and then goes missing. These tests check the
declarations against each other, so prose alone no longer passes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from baize.definition import (
    TRUST_CLASSES,
    Authority,
    GameDefinition,
    PrivateVisibility,
)

GAMES_DIR = Path(__file__).resolve().parent.parent.parent / "games"

# Prose that claims a zone's own contents are kept from somebody. Narrow on
# purpose: a bare "hidden" or "secret" catches Clue's secret passages and
# notes that say a zone is deliberately public, neither of which is a fault.
HIDING = re.compile(
    r"face.down|conceal|hidden from|private to|not visible|unseen", re.I
)


def game_paths() -> list[Path]:
    return sorted(GAMES_DIR.glob("*.json"))


def load(path: Path) -> GameDefinition:
    return GameDefinition.from_json(path.read_text())


def ids() -> list[str]:
    return [path.stem for path in game_paths()]


@pytest.fixture(scope="module")
def definitions() -> list[tuple[str, GameDefinition, dict]]:
    """Every game, as a name, a parsed definition and its raw JSON."""
    out = []
    for path in game_paths():
        out.append((path.stem, load(path), json.loads(path.read_text())))
    return out


def non_public(definition: GameDefinition) -> list[str]:
    return [
        name
        for name, zone in definition.zones.items()
        if zone.visibility != "public"
    ]


class TestImperfectInformationIsDeclared:
    """A game of imperfect information must hide something in its zones."""

    def test_every_imperfect_game_has_a_non_public_zone(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        # Stratego and Risk both failed this: Stratego kept its piece ranks
        # in a note and one authority string, and Risk had no cards at all.
        offenders = [
            name
            for name, definition, _ in definitions
            if definition.game.information == "imperfect" and not non_public(definition)
        ]
        assert not offenders, (
            f"declared imperfect with nothing hidden in any zone: {offenders}"
        )

    def test_every_game_hiding_something_says_it_is_imperfect(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        offenders = [
            name
            for name, definition, _ in definitions
            if non_public(definition) and definition.game.information != "imperfect"
        ]
        assert not offenders, f"hides something but claims perfect information: {offenders}"


class TestHiddenMeansHiddenFromEveryone:
    """`hidden` is state no player holds; `{private: x}` is state x holds."""

    def test_no_public_zone_claims_to_hide_its_contents(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        # There is no exception list. Mahjong's melds zone was the one
        # entry: a concealed kan sat face down in a public zone, and
        # redaction reads no component's facing, so it leaked to everyone.
        # The kan has its own private zone now, which is the only way this
        # model keeps something secret.
        offenders = []
        for name, _, raw in definitions:
            for zone, body in raw["zones"].items():
                if body["visibility"] != "public":
                    continue
                note = body.get("note") or ""
                if HIDING.search(note):
                    offenders.append(f"{name}.{zone}: {note[:70]}")
        assert not offenders, (
            "public zones whose notes claim to hide something; either the "
            f"zone is mis-declared or the note is wrong: {offenders}"
        )

    def test_a_zone_private_to_a_role_names_a_seat_or_a_declared_group(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        # "owner" and "others" are resolved per player; anything else must be
        # a seat the game declares or a group it declares. This used to carry
        # a hardcoded allowlist of group names -- {"spies", "merlin",
        # "werewolves", "holder"} -- which caught typos but lived in a test
        # file, where neither engine could see it and no definition had to
        # say anything. The groups are now declared, so this walks the
        # declarations instead of a list maintained here.
        structural = {"owner", "others"}
        offenders = []
        for name, definition, _ in definitions:
            declared = definition.game.players
            seats = set(declared) if isinstance(declared, list) else set()
            for zone, body in definition.zones.items():
                visibility = body.visibility
                if not isinstance(visibility, PrivateVisibility):
                    continue
                role = visibility.private
                if role in structural or role in seats or role in definition.groups:
                    continue
                offenders.append(f"{name}.{zone} is private to {role!r}")
        assert not offenders, offenders

    def test_every_declared_group_says_what_fixes_its_membership(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        # A group is a promise that an audience is real and unresolvable. The
        # zone it points at is the state that fixes who belongs, so it has to
        # exist for the promise to mean anything.
        offenders = []
        for name, definition, _ in definitions:
            for group_name, group in definition.groups.items():
                if group.determined_by not in definition.zones:
                    offenders.append(
                        f"{name}.{group_name} determined_by "
                        f"{group.determined_by!r}, which is not a zone"
                    )
        assert not offenders, offenders

    def test_a_group_whose_audience_is_secret_is_not_also_a_seat(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        # If the audience were a seat it would be public, and a group whose
        # membership is declared secret would be lying. This is the check
        # that keeps "secret" honest rather than decorative.
        offenders = []
        for name, definition, _ in definitions:
            declared = definition.game.players
            seats = set(declared) if isinstance(declared, list) else set()
            for group_name, group in definition.groups.items():
                if group.membership == "secret" and group_name in seats:
                    offenders.append(f"{name}.{group_name} is a seat and a secret group")
        assert not offenders, offenders


class TestRevealsAreDeclaredWhereTheyCanBe:
    """Hidden state that becomes public should say so in the definition."""

    def test_the_schema_feature_for_scheduled_reveals_is_used(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        # visibility_transitions is implemented in both engines and was
        # declared by no definition at all, so the reveal half of every
        # hidden-state game lived in prose. Both engines fire on a phase
        # change, so only a reveal at a phase boundary can be declared;
        # Bridge's dummy is one.
        users = [name for name, definition, _ in definitions if definition.visibility_transitions]
        assert users, "no definition exercises visibility_transitions"

    def test_a_declared_transition_names_a_real_zone_and_phase(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        for name, definition, _ in definitions:
            phases = {phase.name for phase in definition.phases}
            for transition in definition.visibility_transitions:
                assert transition.zone in definition.zones, f"{name}: {transition.zone}"
                # A transition with no phase can never fire in either
                # engine, because both match on the phase being entered.
                assert transition.phase in phases, (
                    f"{name}: transition on {transition.zone} has phase "
                    f"{transition.phase!r}, which is not a phase of this game"
                )


class TestAuthorityMatchesTheZones:
    """What the authority block claims and what the zones say must agree."""

    def test_a_game_that_deals_privately_has_somewhere_to_deal_to(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        offenders = []
        for name, definition, _ in definitions:
            deals = [
                entry
                for entry in definition.authority.server_only
                if entry.startswith(("deal", "deal_"))
            ]
            if not deals:
                continue
            private = [
                zone
                for zone in definition.zones.values()
                if isinstance(zone.visibility, PrivateVisibility)
            ]
            if not private:
                offenders.append(f"{name} deals ({deals}) with no private zone")
        assert not offenders, offenders

    def test_client_verifiable_does_not_read_what_no_client_can_see(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """The claim the three-tier architecture actually rests on.

        A reference check establishes that an authority entry names something
        real; it cannot establish that the entry is in the right list. An
        operation listed ``client_verifiable`` while reading a zone no client
        can read is a claim no client can honour, and nothing else reports it.
        Two were found this way: Gin Rummy declared a draw from its face-down
        stock client-verifiable, and Ticket to Ride a blind draw from its
        train deck. Both are server business, because the client cannot know
        which card it got.

        The rule is narrow in two deliberate ways.

        It reads only the zone an entry draws *from*, which the corpus writes
        first and the authority grammar also spells ``source -> dest``.
        Writing into a zone a client cannot read is fine: Cribbage's
        ``discard(hand, crib)`` is client-verifiable because a player
        discards cards they hold and the legality follows from their own
        hand, with the hidden crib only on the receiving end.

        It treats ``{private: owner}`` as readable, because the owner is the
        actor and reads their own: ``play(hand, trick)`` in Hearts and Spades
        and nine more like it are exactly right. Only ``hidden``, and private
        to a role that is not the owner, are unreadable by the one checking.

        What this still cannot see is an entry whose arguments do not name the
        zone it reads -- a bare capability such as ``score_calculation``
        names nothing, and 176 of the 255 client_verifiable entries name no
        declared rule to recover one from. See baize-0a1h.
        """
        offenders = []
        for name, definition, _ in definitions:
            for entry in definition.authority.client_verifiable:
                parsed = Authority.parse_entry(entry)
                if parsed is None:
                    continue
                _verb, args = parsed
                if not args:
                    continue
                source = args[0].split("/")[0]
                zone = definition.zones.get(source)
                if zone is None:
                    continue
                visibility = zone.visibility
                unreadable = visibility == "hidden" or (
                    isinstance(visibility, PrivateVisibility)
                    and visibility.private != "owner"
                )
                if unreadable:
                    shown = (
                        visibility
                        if isinstance(visibility, str)
                        else f"private to {visibility.private}"
                    )
                    offenders.append(
                        f"{name}: client_verifiable {entry!r} reads {source!r}, "
                        f"which is {shown}"
                    )
        assert not offenders, offenders

    def test_the_audit_above_is_looking_at_something(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """A check that passes because it inspects nothing is worse than none.

        The narrowing above -- source position only, owner-private counted as
        readable -- could be narrowed to nothing by a parse change without a
        single test failing. So this asserts the check still has a corpus to
        work on: entries that name a zone at all, and among them the
        owner-private reads the narrowing deliberately permits.
        """
        named_a_zone = 0
        owner_private_reads = 0
        for _name, definition, _raw in definitions:
            for entry in definition.authority.client_verifiable:
                parsed = Authority.parse_entry(entry)
                if parsed is None:
                    continue
                _verb, args = parsed
                for arg in args:
                    zone = definition.zones.get(arg.split("/")[0])
                    if zone is None:
                        continue
                    named_a_zone += 1
                    if (
                        isinstance(zone.visibility, PrivateVisibility)
                        and zone.visibility.private == "owner"
                    ):
                        owner_private_reads += 1
        assert named_a_zone >= 40, named_a_zone
        assert owner_private_reads >= 8, owner_private_reads


class TestAuthorityIsSpelledOneWay:
    """One operation, one spelling, and one trust claim per operation.

    The entry grammar is reference-checked, so an argument that names
    nothing is caught. What was never checked is that the same operation is
    written the same way twice, and across the catalog it was not: a dice
    roll appeared as ``roll(2d6)``, ``roll_dice(attack)`` and a bare
    ``roll_dice``, and a shuffle-then-deal appeared both as
    ``shuffle_and_deal`` and as the two verbs it names. Nothing can derive
    an operation's meaning from a verb spelled three ways, and a validator
    cannot catch a fourth being invented.
    """

    # Compounds that name operations the catalog already has verbs for, and
    # aliases of a verb it already spells another way. A game may name its
    # own operations -- fill_box and deal_to_forehead are nobody else's --
    # so this bans only the duplicates, not game-specific vocabulary.
    ALIASES = frozenset({
        "roll_dice",        # roll(dice) / roll(2d6)
        "shuffle_and_deal", # shuffle(X) then deal(X, Y)
        "deal_cards",       # deal(deck, hand)
        "deal_roles",       # deal(role_card, role)
        "deal_all",         # deal(deck, hand)
    })

    def test_no_entry_uses_a_banned_alias(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        offenders = [
            (name, entry)
            for name, definition, _ in definitions
            for entry in definition.authority.entries()
            if Authority.parse_entry(entry)[0] in self.ALIASES
        ]
        assert not offenders, (
            f"operations the catalog already spells another way: {offenders}"
        )

    def test_a_phase_spells_its_action_as_the_authority_list_does(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """A phase naming an operation must spell it with its arguments.

        Three phases declared ``announce_deaths``, ``collect_ante`` and
        ``discard_all`` while the authority list gave each one arguments.
        The cross-check in ``GameDefinition.validate`` compares verbs only,
        so it passed both spellings and neither was wrong enough to notice.
        """
        offenders = []
        for name, definition, _ in definitions:
            by_verb = {
                Authority.parse_entry(e)[0]: e
                for e in definition.authority.entries()
            }
            for phase in definition.phases:
                actions = phase.server_action
                if actions is None:
                    continue
                for action in (
                    [actions] if isinstance(actions, str) else actions
                ):
                    verb, args = Authority.parse_entry(action)
                    declared = by_verb.get(verb)
                    if declared is None or args:
                        continue
                    if Authority.parse_entry(declared)[1]:
                        offenders.append((name, phase.name, action, declared))
        assert not offenders, (
            f"phase spells an operation bare that authority gives arguments: "
            f"{offenders}"
        )

    def test_no_operation_is_filed_under_two_trust_claims(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """An operation needs trust, or it does not. It cannot be both.

        Azul filed ``adjacency_scoring`` under both client-verifiable and
        WASM, and three more games filed one operation bare in one list and
        with arguments in another.

        A verb alone is not the test, because a verb shared by two
        operations that differ in their arguments is exactly right:
        Gin Rummy's ``draw(stock, hand)`` is server-only because the stock
        is hidden, while ``draw(discard)`` is client-verifiable because the
        discard is public, and Backgammon splits ``move`` the same way. What
        is wrong is the same verb appearing in two lists with one of them
        saying nothing about which operation it means.
        """
        offenders = []
        for name, definition, _ in definitions:
            a = definition.authority
            seen: dict[str, tuple[str, list[str]]] = {}
            for which, entries in (
                ("server_only", a.server_only),
                ("client_verifiable", a.client_verifiable),
                ("wasm_required", a.wasm_required),
            ):
                for entry in entries:
                    verb, args = Authority.parse_entry(entry)
                    verb = verb.removeprefix("wasm:")
                    prior = seen.get(verb)
                    if (
                        prior is not None
                        and prior[0] != which
                        and (not args or not prior[1])
                    ):
                        offenders.append((name, verb, prior[0], which))
                    seen[verb] = (which, args)
        assert not offenders, (
            f"one operation claimed by two authority lists: {offenders}"
        )


class TestEveryTrustedOperationSaysWhatTrustItNeeds:
    """`server_only` said that trust was needed, never which kind.

    Nine operations across the catalogue were filed there while needing no
    trust at all -- Power Grid's bureaucracy arithmetic, Settlers' resource
    distribution, Backgammon's re-entry from the bar, Fury of Dracula's open
    hunter placement and public time track -- because the server happened to
    be the thing that ran them. Prose said so for years and nothing checked
    it. Requiring a class is what turned each of them from a comment into a
    failing test, since there is no class for needing nothing.
    """

    def test_every_server_only_entry_has_exactly_one_class(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        offenders = []
        for name, definition, _ in definitions:
            try:
                definition.authority.check_classes()
            except Exception as exc:  # noqa: BLE001 -- the message is the report
                offenders.append((name, str(exc)))
        assert not offenders, f"unclassified or misclassified trust: {offenders}"

    def test_no_definition_invents_a_class(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """The vocabulary is closed, so that a class is arguable.

        A reviewer should be able to say "that is not hidden state, it is a
        query over it" and be making a checkable claim, which an open
        vocabulary cannot support.
        """
        offenders = [
            (name, cls)
            for name, definition, _ in definitions
            for cls in definition.authority.classes
            if cls not in TRUST_CLASSES
        ]
        assert not offenders, f"class outside the vocabulary: {offenders}"

    def test_no_class_names_a_protocol(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """A class says what trust is needed, never who provides it.

        An earlier draft of this vocabulary named MLS profiles -- commit
        reveal, beacon, deal -- which would have put the provider in the
        definition and made a trusted server and an MLS group read it
        differently. The binding owns that table; this guards the boundary by
        name, since the names are the part that would leak.
        """
        protocols = {
            "commit_reveal",
            "mental_poker",
            "beacon",
            "trusted_server",
            "ballot",
            "deal",
            "mls",
        }
        offenders = [
            (name, cls)
            for name, definition, _ in definitions
            for cls in definition.authority.classes
            if cls in protocols
        ]
        assert not offenders, f"class names a protocol, not a class of trust: {offenders}"


class TestRunsAreDerivedNotDeclared:
    """A run is the closure of what an operation links, not one zone.

    Nothing declares which zones a run covers; it follows from entries that
    are already reference-checked, so there is no second place for it to
    disagree with itself. These check the derivation against the two cases
    that pin it.
    """

    def test_a_reserve_keeps_one_deck_in_one_run(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """Mahjong's wall and dead wall look like two decks and are one.

        ``reserve(wall, dead_wall, count:14)`` moves positions from the first
        into the second, so anything opening them as separate runs could not
        carry that operation. Grouping by an operation's first argument gets
        exactly this wrong, and Skip-Bo's draw pile and stockpile with it.
        """
        for name, definition, raw in definitions:
            if name not in {"mahjong", "skip-bo"}:
                continue
            known = set(raw.get("zones") or {}) | set(raw.get("components") or {})
            runs = definition.authority.runs(known)
            assert len(runs) == 1, f"{name}: one deck, one run, got {runs}"
            if name == "mahjong":
                assert {"wall", "dead_wall"} <= set(runs[0]), runs

    def test_unlinked_decks_stay_separate_runs(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """Pandemic's two decks never exchange positions.

        A transport must open them separately. Five games in the catalogue have
        more than one run, and two of them -- Fury of Dracula and Root -- need
        three.
        """
        for name, definition, raw in definitions:
            if name != "pandemic":
                continue
            known = set(raw.get("zones") or {}) | set(raw.get("components") or {})
            runs = definition.authority.runs(known)
            assert len(runs) == 2, f"two decks, two runs, got {runs}"
            assert not set(runs[0]) & set(runs[1]), f"runs overlap: {runs}"

    def test_a_run_never_holds_an_undeclared_name(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """A count is part of a verb's shape, not a member of the run."""
        offenders = []
        for name, definition, raw in definitions:
            known = set(raw.get("zones") or {}) | set(raw.get("components") or {})
            for run in definition.authority.runs(known):
                offenders += [(name, member) for member in run if member not in known]
        assert not offenders, f"run holds something undeclared: {offenders}"

    def test_no_zone_belongs_to_two_runs(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """Holds by construction, and is checked anyway.

        ``runs`` partitions, so this cannot fail while the derivation is
        union-find; the issue that specified the check (baize-6w6y) wanted it
        as a guard against a *declared* membership disagreeing with the
        entries. Deriving the membership removed that possibility, and this
        test is what would notice if the derivation stopped partitioning.
        """
        offenders = []
        for name, definition, raw in definitions:
            known = set(raw.get("zones") or {}) | set(raw.get("components") or {})
            seen: dict[str, int] = {}
            for i, run in enumerate(definition.authority.runs(known)):
                for member in run:
                    if member in seen:
                        offenders.append((name, member, seen[member], i))
                    seen[member] = i
        assert not offenders, f"a zone in two runs: {offenders}"

    def test_hidden_state_touches_something_hidden(
        self, definitions: list[tuple[str, GameDefinition, dict]]
    ) -> None:
        """A run over public zones is a run over nothing.

        This is the check that makes the class arguable rather than
        decorative, and it earned its place immediately: Dominion's
        ``discard_all(play_area, discard)`` and Indian Poker's
        ``collect_ante(chips, pot)`` were both classified ``hidden_state``
        while every zone they name is public. Both were public-to-public
        moves that needed no trust at all, and both are now
        ``client_verifiable``.

        It reads only the zones an entry names, so an entry naming components
        alone is not examined; a component has no visibility of its own.
        """
        offenders = []
        for name, definition, raw in definitions:
            zones = raw.get("zones") or {}
            for entry in definition.authority.classes.get("hidden_state", []):
                _, atoms = Authority.parse_entry(entry)
                named = [z for z in (a.split("/")[0] for a in atoms) if z in zones]
                if not named:
                    continue
                if all(zones[z].get("visibility") == "public" for z in named):
                    offenders.append((name, entry, named))
        assert not offenders, (
            f"hidden_state over zones that are all public: {offenders}"
        )
