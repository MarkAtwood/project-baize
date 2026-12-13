"""Tests for Root: four factions playing by genuinely different rules.

Root (Leder Games, 2018) is the canonical asymmetric-powers game. Four
factions race the same thirty points by different verbs: the Marquise de Cat
scores by building, the Eyrie Dynasties by how many roosts stand each
Evening, the Woodland Alliance by spreading sympathy, and the Vagabond by
aid, quests and crafting. They do not share an action economy -- the Marquise
has three actions, the Eyrie must fulfil a public Decree or fall into
Turmoil, the Alliance gets one action per officer, and the Vagabond acts
until it runs out of unexhausted items.

It was added because the corpus had no game of this shape. Coup was the
nearest thing and is not the same: its powers belong to hidden cards that
players bluff about holding, not to a player.

These tests cover three things: that the four factions really are declared
separately rather than as one parameterised seat, that the Alliance's
supporter stack is readable by the Alliance alone -- checked through the
engine's own filter, not by reading the declaration -- and that the places
where the schema cannot yet express the asymmetry are recorded rather than
glossed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baize.definition import GameDefinition, PrivateVisibility
from baize.runtime import GameSession
from baize.state import SetState, StackState
from baize.visibility import filter_for_viewer

_GAME_PATH = Path(__file__).parent.parent.parent / "games" / "root.json"

FACTIONS = ["marquise", "eyrie", "alliance", "vagabond"]


def _load() -> GameDefinition:
    return GameDefinition.from_json(_GAME_PATH.read_text())


@pytest.fixture(scope="module")
def defn() -> GameDefinition:
    return _load()


class TestTheFourFactions:

    def test_each_faction_is_its_own_seat(self, defn: GameDefinition) -> None:
        # Not ["P1".."P4"]: the rules name the factions, so the seats must.
        assert defn.game.players == FACTIONS

    def test_the_game_is_imperfect_information(self, defn: GameDefinition) -> None:
        assert defn.game.information == "imperfect"

    def test_every_faction_has_its_own_phases(self, defn: GameDefinition) -> None:
        # Birdsong, Daylight and Evening mean something different to each
        # faction, so there is no shared turn structure to factor out.
        names = {p.name for p in defn.phases}
        for faction in FACTIONS:
            own = {n for n in names if n.startswith(faction)}
            assert len(own) >= 3, f"{faction} has only {own}"

    def test_the_eyrie_has_a_decree_resolution_phase_nobody_else_has(
        self, defn: GameDefinition
    ) -> None:
        names = [p.name for p in defn.phases]
        assert "eyrie_resolve_decree" in names
        assert not any(
            n.endswith("resolve_decree") and not n.startswith("eyrie") for n in names
        )

    def test_each_faction_has_at_least_one_rule_of_its_own(
        self, defn: GameDefinition
    ) -> None:
        for faction in ("marquise", "eyrie", "alliance", "vagabond"):
            assert any(
                name.startswith(faction) for name in defn.rules
            ), f"{faction} has no rule naming it"

    def test_the_factions_do_not_share_their_scoring_path(
        self, defn: GameDefinition
    ) -> None:
        # The library note is the only place the four paths are stated
        # together, so it is load-bearing documentation.
        assert "note" in defn.library
        note = defn.library["note"]
        for word in ("building", "roosts", "sympathy", "quests"):
            assert word in note


class TestTheAlliancesSecret:
    """The supporter stack, checked through the filter rather than the file."""

    @staticmethod
    def _view(defn: GameDefinition, viewer: str):
        session = GameSession(defn)
        session.runtime.status = "in_progress"
        return filter_for_viewer(session.to_wire_state(), viewer, defn)

    def test_supporters_are_private_to_the_alliance_seat(
        self, defn: GameDefinition
    ) -> None:
        vis = defn.zones["alliance_supporters"].visibility
        assert isinstance(vis, PrivateVisibility)
        # Not "owner": the zone is shared, and the seat that may read it is
        # named. This is the same branch of private_role_admits that lets
        # Fury of Dracula give dracula its own hand.
        assert vis.private == "alliance"

    def test_the_alliance_can_read_its_own_supporters(
        self, defn: GameDefinition
    ) -> None:
        view = self._view(defn, "alliance")
        zone = view.zones["alliance_supporters"]
        assert isinstance(zone, (StackState, SetState))

    def test_no_other_faction_can_read_the_supporters(
        self, defn: GameDefinition
    ) -> None:
        for viewer in ("marquise", "eyrie", "vagabond"):
            view = self._view(defn, viewer)
            zone = view.zones["alliance_supporters"]
            assert not getattr(zone, "components", []), (
                f"{viewer} must not read the Alliance's supporters"
            )

    def test_the_supporter_count_is_public(self, defn: GameDefinition) -> None:
        # Opponents must know a revolt is affordable without knowing where,
        # which is exactly a redacted stack: count kept, contents gone.
        view = self._view(defn, "marquise")
        zone = view.zones["alliance_supporters"]
        assert hasattr(zone, "count"), "a redacted stack keeps its count"

    def test_the_ruins_are_hidden_from_everyone_including_the_vagabond(
        self, defn: GameDefinition
    ) -> None:
        # The buried items are the server's secret, not a player's: the
        # Vagabond discovers them by exploring and does not know them first.
        assert defn.zones["ruins"].visibility == "hidden"
        view = self._view(defn, "vagabond")
        assert not getattr(view.zones["ruins"], "components", [])

    def test_every_faction_hand_is_private_to_its_owner(
        self, defn: GameDefinition
    ) -> None:
        vis = defn.zones["hand"].visibility
        assert isinstance(vis, PrivateVisibility)
        assert vis.private == "owner"
        assert defn.zones["hand"].per_player is True

    def test_the_decree_is_public_because_that_is_the_eyries_price(
        self, defn: GameDefinition
    ) -> None:
        assert defn.zones["eyrie_decree"].visibility == "public"


class TestTheMap:

    def test_twelve_clearings_and_six_forests(self, defn: GameDefinition) -> None:
        # One space-graph, not a board with a separate forest layer: Root's
        # forests are spaces the Vagabond occupies, adjacent to the clearings
        # enclosing them.
        props = defn.zones["map"].node_properties
        kinds = [p["space_type"] for p in props.values()]
        assert kinds.count("clearing") == 12
        assert kinds.count("forest") == 6
        assert len(defn.zones["map"].nodes) == 18

    def test_every_edge_joins_two_declared_clearings(
        self, defn: GameDefinition
    ) -> None:
        nodes = set(defn.zones["map"].nodes)
        for edge in defn.zones["map"].edges:
            assert len(edge) == 2
            for end in edge:
                assert end in nodes, f"edge names {end}, which is not a clearing"

    def test_every_clearing_has_a_suit_and_building_slots(
        self, defn: GameDefinition
    ) -> None:
        props = defn.zones["map"].node_properties
        assert set(props) == set(defn.zones["map"].nodes)
        for name, p in props.items():
            if p["space_type"] == "clearing":
                assert p["suit"] in ("fox", "rabbit", "mouse"), name
                assert p["building_slots"] >= 1, name
            else:
                # A forest has no suit and nothing may be built in one.
                assert p["suit"] == "none", name
                assert p["building_slots"] == 0, name

    def test_the_map_is_connected(self, defn: GameDefinition) -> None:
        # A clearing nothing reaches would be unplayable.
        edges = defn.zones["map"].edges
        adjacency: dict[str, set[str]] = {n: set() for n in defn.zones["map"].nodes}
        for a, b in edges:
            adjacency[a].add(b)
            adjacency[b].add(a)
        seen = {"c1"}
        stack = ["c1"]
        while stack:
            for nxt in adjacency[stack.pop()]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        assert seen == set(adjacency), f"unreachable: {set(adjacency) - seen}"

    def test_only_the_vagabond_uses_the_forests(self, defn: GameDefinition) -> None:
        assert "vagabond" in defn.zones["map"].note.lower()

    def test_every_forest_borders_at_least_three_clearings(
        self, defn: GameDefinition
    ) -> None:
        props = defn.zones["map"].node_properties
        clearings = {n for n, p in props.items() if p["space_type"] == "clearing"}
        bordering: dict[str, set[str]] = {
            n: set() for n, p in props.items() if p["space_type"] == "forest"
        }
        for a, b in defn.zones["map"].edges:
            for forest, other in ((a, b), (b, a)):
                if forest in bordering and other in clearings:
                    bordering[forest].add(other)
        for forest, borders in bordering.items():
            assert len(borders) >= 3, f"{forest} borders only {borders}"

    def test_the_map_is_drawn_from_an_image_with_fixed_sites(
        self, defn: GameDefinition
    ) -> None:
        # Root's clearings are positions on an illustration; no tiling
        # generates them. This is the presentation escape hatch in use.
        assert defn.presentation is not None
        layout = defn.presentation.table["map"]
        assert layout.image == "root-map.svg"
        assert len(layout.sites) == 18
        assert set(layout.sites) == set(defn.zones["map"].nodes)


class TestAuthority:

    def test_only_shuffles_deals_and_dice_need_the_server(
        self, defn: GameDefinition
    ) -> None:
        for action in defn.authority.server_only:
            assert any(
                verb in action for verb in ("shuffle", "deal", "place", "roll")
            ), f"{action} should not need the server"

    def test_the_alliances_power_is_verifiable_because_paying_reveals(
        self, defn: GameDefinition
    ) -> None:
        # The interesting case, and one this definition got wrong in both
        # directions before getting it right. The supporter stack is private
        # to the Alliance, so it looks as though no opponent could check that
        # a revolt was paid for. They can: supporters are spent by discarding
        # them face up, and the discard is public, so the payment reveals its
        # own suit and count. What stays secret is the stack at rest, and no
        # rule depends on that.
        assert defn.zones["alliance_supporters"].visibility.private == "alliance"
        assert defn.zones["discard"].visibility == "public"
        assert "alliance_sympathy_cost" in defn.authority.client_verifiable
        for rule in (
            "alliance_revolt_costs_supporters",
            "alliance_sympathy_cost_rises",
        ):
            assert "face up" in defn.rules[rule].constraint, rule

    def test_the_eyries_power_is_public_and_therefore_verifiable(
        self, defn: GameDefinition
    ) -> None:
        # The contrast that makes the point: asymmetry is not what defeats
        # verification. The Decree is as asymmetric as the supporter stack
        # and entirely public.
        assert defn.zones["eyrie_decree"].visibility == "public"
        assert "eyrie_decree_fulfilment" in defn.authority.client_verifiable

    def test_no_power_rests_on_a_secret_that_stays_secret(
        self, defn: GameDefinition
    ) -> None:
        # The property that makes Root playable by four people with no
        # referee, and the reason it needs no proof machinery: every cost
        # reveals when it is paid. Outrage is the sharpest case -- it takes a
        # card out of the remover's own hand, which the remover must show to
        # be of the right suit.
        note = defn.zones["alliance_supporters"].note
        assert "no referee" in note
        assert "outrage" in note.lower()

    def test_the_battle_dice_need_the_server(self, defn: GameDefinition) -> None:
        # Everything after the roll follows from it, so the roll is the only
        # part of a battle a client cannot do for itself.
        assert any("roll" in a for a in defn.authority.server_only)
        assert "battle_resolution" in defn.authority.client_verifiable

    def test_everything_authority_names_exists(
        self, defn: GameDefinition
    ) -> None:
        # authority listed roll(battle_dice) and no battle_dice existed: the
        # test above passed on the string alone.
        #
        # This holds for Root and is deliberately not asserted corpus-wide,
        # because it is not true there. An authority entry is free-form
        # prose carrying arguments, so deal(deck, hand, 5) names a count and
        # validate_placement(ship_type, start_cell, orientation) names
        # parameters, neither of which is a zone. Fifty-one such strings do
        # not resolve. Nothing validates these at all: see baize-week.
        import re

        names = {
            n
            for a in defn.authority.server_only
            for group in re.findall(r"\(([^)]*)\)", a)
            for n in (p.strip() for p in group.split(","))
            if n
        }
        known = set(defn.zones) | set(defn.components)
        assert names, "no server_only entry names anything"
        assert names <= known, f"authority names what does not exist: {names - known}"

    def test_the_battle_dice_are_two_twelve_sided(
        self, defn: GameDefinition
    ) -> None:
        dice = defn.components["battle_dice"]
        assert dice.count == 2
        assert dice.physical_form == "d12_standard"
        faces = dice.properties["faces"]
        assert len(faces) == 12
        assert set(faces) == {0, 1, 2, 3}

    def test_the_rule_of_clearing_is_client_verifiable(
        self, defn: GameDefinition
    ) -> None:
        # It is a function of public pieces on a public map.
        assert "rule_of_clearing" in defn.authority.client_verifiable


class TestWhatTheSchemaCannotYetSay:
    """Limits found by writing this definition, asserted so they stay visible.

    These are not failures. Each records a place where the encoding is a
    workaround, so that if the schema grows a way to say it properly these
    tests fail and point at the definition that should be rewritten.
    """

    def test_faction_powers_are_bound_to_seat_names(
        self, defn: GameDefinition
    ) -> None:
        # The only way to say "the Alliance may read this" is to make
        # `alliance` a seat. That works, and it costs the thing Root is
        # famous for: you cannot choose which factions are in play, because
        # choosing would change the seat names.
        assert defn.game.players == FACTIONS
        assert isinstance(defn.zones["alliance_supporters"].visibility, PrivateVisibility)

    def test_a_two_or_three_player_game_cannot_be_expressed(
        self, defn: GameDefinition
    ) -> None:
        # Root plays 2-4 with a chosen subset of factions. With factions as
        # fixed seats the player count is fixed too.
        assert len(defn.game.players) == 4

    def test_warrior_counts_cannot_differ_per_faction(
        self, defn: GameDefinition
    ) -> None:
        # Marquise 25, Eyrie 20, Alliance 10, Vagabond none. A per_player
        # component takes one count for every player, so the real numbers
        # live in a note.
        warrior = defn.components["warrior"]
        assert warrior.owner == "per_player"
        assert warrior.count == 75, "the sum, because per-faction counts cannot be said"
        assert "25" in warrior.note and "Vagabond none" in warrior.note

    def test_faction_powers_themselves_are_prose(self, defn: GameDefinition) -> None:
        # As in Coup, what a power *does* is a note. Nothing validates that
        # the Eyrie's Decree obligation is consistent, or that the
        # Vagabond's item economy terminates.
        for rule in defn.rules.values():
            assert rule.constraint, "every rule states its constraint in prose"

    def test_the_definition_is_honest_about_the_vagabond_having_no_warriors(
        self, defn: GameDefinition
    ) -> None:
        # The Vagabond is a single pawn. Declaring it as a warrior count of
        # zero is impossible, so it gets its own component.
        assert defn.components["vagabond_pawn"].count == 1
        assert defn.components["vagabond_pawn"].owner == "vagabond"


class TestRoundTrip:

    def test_the_definition_survives_a_round_trip(self) -> None:
        defn = _load()
        again = GameDefinition.from_json(defn.to_json())
        assert again.game.players == defn.game.players
        assert len(again.zones) == len(defn.zones)
        assert len(again.phases) == len(defn.phases)

    def test_the_library_survives(self) -> None:
        defn = _load()
        assert "note" in json.loads(defn.to_json())["library"]
