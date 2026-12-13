"""Visibility model test runner for Baize (baize-562.4).

Loads test vectors from tests/vectors/visibility.json, builds the game
state described therein, then applies visibility filtering for each viewer
and asserts the expected visible/hidden invariants.

Run: python -m pytest tests/test_visibility_python.py -v
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

# Ensure the Python package is importable.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "python"))

from baize.definition import GameDefinition, PrivateVisibility, Zone
from baize.error import ParseError, ValidationError
from baize.runtime import (
    ComponentData,
    ComponentId,
    GameSession,
    SetZone,
    StackZone,
)
from baize.state import (
    ComponentInstance,
    CounterState,
    GameState,
    GridState,
    PlayerState,
    SetState,
    SlotState,
    StackState,
    TrackState,
    ZoneState,
)

# ---------------------------------------------------------------------------
# Load test vectors
# ---------------------------------------------------------------------------

VECTORS_PATH = PROJECT_ROOT / "tests" / "vectors" / "visibility.json"


def load_vectors() -> dict[str, Any]:
    with open(VECTORS_PATH) as f:
        return json.load(f)


def build_game_definition(vectors: dict[str, Any]) -> GameDefinition:
    raw = json.dumps(vectors["game_definition"])
    return GameDefinition.from_json(raw)


def build_session(vectors: dict[str, Any]) -> GameSession:
    definition = build_game_definition(vectors)
    session = GameSession(definition)
    session.runtime.status = "in_progress"

    setup = vectors["setup"]
    for comp in setup["components"]:
        id_str = comp["id"]
        comp_type = comp["component_type"]
        zone_name = comp["zone"]
        owner = comp.get("owner")
        properties = comp.get("properties", {})

        cid = session.runtime.components.insert(
            ComponentData(
                id=ComponentId(0),
                string_id=id_str,
                component_type=comp_type,
                owner=owner,
                properties=dict(properties),
            )
        )

        # Place into the correct zone.
        if owner and owner in session.runtime.players:
            player = session.runtime.players[owner]
            if zone_name in player.zones:
                zone = player.zones[zone_name]
                if isinstance(zone, SetZone):
                    zone.set_add(cid)
                elif isinstance(zone, StackZone):
                    zone.stack_push(cid)
                continue

        # Shared zone
        if zone_name in session.runtime.zones:
            zone = session.runtime.zones[zone_name]
            if isinstance(zone, SetZone):
                zone.set_add(cid)
            elif isinstance(zone, StackZone):
                zone.stack_push(cid)
            else:
                raise ValueError(f"unexpected zone type for {zone_name}: {type(zone)}")
        else:
            raise ValueError(f"zone {zone_name} not found")

    return session


# ---------------------------------------------------------------------------
# Visibility filtering (the logic under test)
# ---------------------------------------------------------------------------


def zone_component_ids(zone: ZoneState) -> list[str]:
    """Extract component IDs from a wire zone state."""
    if isinstance(zone, (StackState, SetState)):
        return [c.id for c in zone.components]
    if isinstance(zone, GridState):
        ids = []
        for v in zone.cells.values():
            if v is None:
                continue
            if isinstance(v, list):
                ids.extend(c.id for c in v)
            elif isinstance(v, ComponentInstance):
                ids.append(v.id)
        return ids
    if isinstance(zone, SlotState):
        return [zone.component.id] if zone.component else []
    if isinstance(zone, CounterState):
        return []
    if isinstance(zone, TrackState):
        ids = []
        for cs in zone.positions.values():
            ids.extend(c.id for c in cs)
        return ids
    return []


def zone_component_count(zone: ZoneState) -> int:
    """Count components in a wire zone state."""
    return len(zone_component_ids(zone))


def redacted_zone(zone: ZoneState, count: int) -> ZoneState:
    """Return a redacted copy of a zone: same type, empty contents, count preserved."""
    if isinstance(zone, StackState):
        return StackState(components=[], count=count)
    if isinstance(zone, SetState):
        return SetState(components=[], count=count)
    if isinstance(zone, GridState):
        return GridState(cells={})
    if isinstance(zone, SlotState):
        return SlotState(component=None)
    if isinstance(zone, CounterState):
        return CounterState(value=zone.value)
    if isinstance(zone, TrackState):
        return TrackState(positions={})
    return zone


def private_role_admits(role: str, owner: str | None, viewer: str) -> bool:
    """Decide whether ``viewer`` may read a zone that is private to ``role``.

    Mirrors ``private_role_admits`` in engine/src/visibility.rs. Three forms
    of role are resolved, and the model has no others:

    - ``"owner"``: the player whose instance of a per-player zone this is.
    - ``"others"``: every player except that one, which is Hanabi's hand.
    - anything else: a seat, the one player who may see it, which is
      Mastermind's codemaker or Scotland Yard's Mr X.

    A role naming no seat resolves to False, so the zone is readable by
    nobody but the server. The catalogue's remaining uses name an audience
    the game's own hidden state picks out, such as ``{private: spies}``,
    and this model cannot resolve those without knowing the secret.
    """
    if role == "owner":
        return owner is not None and owner == viewer
    if role == "others":
        return owner is not None and owner != viewer
    return role == viewer


def filter_for_viewer(
    full_state: GameState,
    viewer: str,
    definition: GameDefinition,
) -> GameState:
    """Apply visibility filtering to produce a player's view.

    - public zones: all components included
    - hidden zones: components stripped, only count retained
    - private zones: whoever the role admits sees the contents, everyone else
      sees only the count; see private_role_admits for the three roles
    - server ("__server__"): sees everything
    """
    if viewer == "__server__":
        return full_state

    # Deep-copy by round-tripping through dict
    state_dict = json.loads(full_state.to_json())
    filtered = GameState._from_dict(state_dict)

    # Filter shared zones
    for zone_name in list(filtered.zones.keys()):
        zone_def = definition.zones.get(zone_name)
        if zone_def is None:
            continue
        vis = zone_def.visibility

        if vis == "public":
            pass  # keep as-is
        elif vis == "hidden":
            count = zone_component_count(filtered.zones[zone_name])
            filtered.zones[zone_name] = redacted_zone(filtered.zones[zone_name], count)
        elif isinstance(vis, PrivateVisibility):
            # A shared zone has no owner, so only a seat can read it.
            if not private_role_admits(vis.private, None, viewer):
                count = zone_component_count(filtered.zones[zone_name])
                filtered.zones[zone_name] = redacted_zone(
                    filtered.zones[zone_name], count
                )

    # Filter per-player zones
    for player_name, player_state in filtered.players.items():
        if player_state.zones is None:
            continue
        for zone_name in list(player_state.zones.keys()):
            zone_def = definition.zones.get(zone_name)
            if zone_def is None:
                continue
            vis = zone_def.visibility

            if vis == "public":
                pass
            elif vis == "hidden":
                count = zone_component_count(player_state.zones[zone_name])
                player_state.zones[zone_name] = redacted_zone(
                    player_state.zones[zone_name], count
                )
            elif isinstance(vis, PrivateVisibility):
                if not private_role_admits(vis.private, player_name, viewer):
                    count = zone_component_count(player_state.zones[zone_name])
                    player_state.zones[zone_name] = redacted_zone(
                        player_state.zones[zone_name], count
                    )

    return filtered


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPublicZone:
    """Public zones: all players see all components."""

    def test_alice_sees_community(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        community = view.zones.get("community")
        assert community is not None
        ids = set(zone_component_ids(community))
        assert ids == {"card-AH", "card-KH", "card-QS"}

    def test_bob_sees_community(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "bob", definition)
        community = view.zones.get("community")
        assert community is not None
        ids = set(zone_component_ids(community))
        assert ids == {"card-AH", "card-KH", "card-QS"}


class TestHiddenZone:
    """Hidden zones: no player sees components; only server does."""

    def test_alice_cannot_see_deck(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        deck = view.zones.get("deck")
        assert deck is not None
        ids = zone_component_ids(deck)
        assert ids == [], f"alice must NOT see deck contents, found: {ids}"

    def test_bob_cannot_see_deck(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "bob", definition)
        deck = view.zones.get("deck")
        assert deck is not None
        ids = zone_component_ids(deck)
        assert ids == [], f"bob must NOT see deck contents, found: {ids}"

    def test_discard_hidden(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        discard = view.zones.get("discard")
        assert discard is not None
        ids = zone_component_ids(discard)
        assert ids == [], f"alice must NOT see discard contents, found: {ids}"

    def test_hidden_zone_count_preserved(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)

        deck = view.zones.get("deck")
        assert isinstance(deck, StackState)
        assert deck.count == 3, f"deck count should be 3, got {deck.count}"

        discard = view.zones.get("discard")
        assert isinstance(discard, SetState)
        assert discard.count == 1, f"discard count should be 1, got {discard.count}"


class TestPrivateZone:
    """Private zones: only the owner sees contents."""

    def test_alice_sees_own_hand(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        alice_player = view.players.get("alice")
        assert alice_player is not None
        assert alice_player.zones is not None
        hand = alice_player.zones.get("hand")
        assert hand is not None
        ids = set(zone_component_ids(hand))
        assert ids == {"card-JD", "card-10S"}

    def test_bob_sees_own_hand(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "bob", definition)
        bob_player = view.players.get("bob")
        assert bob_player is not None
        assert bob_player.zones is not None
        hand = bob_player.zones.get("hand")
        assert hand is not None
        ids = set(zone_component_ids(hand))
        assert ids == {"card-5C", "card-9H", "card-KD"}

    def test_alice_cannot_see_bob_hand(self) -> None:
        """Critical security invariant: alice must NOT see bob's hand."""
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        bob_player = view.players.get("bob")
        assert bob_player is not None
        assert bob_player.zones is not None
        hand = bob_player.zones.get("hand")
        assert hand is not None
        ids = zone_component_ids(hand)
        assert ids == [], f"SECURITY: alice must NOT see bob's hand, found: {ids}"

    def test_bob_cannot_see_alice_hand(self) -> None:
        """Symmetric: bob must NOT see alice's hand."""
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "bob", definition)
        alice_player = view.players.get("alice")
        assert alice_player is not None
        assert alice_player.zones is not None
        hand = alice_player.zones.get("hand")
        assert hand is not None
        ids = zone_component_ids(hand)
        assert ids == [], f"SECURITY: bob must NOT see alice's hand, found: {ids}"

    def test_non_owner_sees_count(self) -> None:
        """Non-owner sees the count of a private zone but not contents."""
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        bob_player = view.players.get("bob")
        assert bob_player is not None
        assert bob_player.zones is not None
        hand = bob_player.zones.get("hand")
        assert isinstance(hand, SetState)
        assert hand.count == 3, f"alice should see bob has 3 cards, got {hand.count}"

        view = filter_for_viewer(full_state, "bob", definition)
        alice_player = view.players.get("alice")
        assert alice_player is not None
        assert alice_player.zones is not None
        hand = alice_player.zones.get("hand")
        assert isinstance(hand, SetState)
        assert hand.count == 2, f"bob should see alice has 2 cards, got {hand.count}"


class TestServerView:
    """Server view includes everything."""

    def test_server_sees_all_zones(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "__server__", definition)

        # Deck
        deck_ids = set(zone_component_ids(view.zones["deck"]))
        assert deck_ids == {"card-2D", "card-3D", "card-4C"}

        # Discard
        discard_ids = zone_component_ids(view.zones["discard"])
        assert discard_ids == ["card-7H"]

        # Community
        comm_ids = set(zone_component_ids(view.zones["community"]))
        assert comm_ids == {"card-AH", "card-KH", "card-QS"}

    def test_server_sees_all_hands(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "__server__", definition)

        alice_hand = view.players["alice"].zones["hand"]
        alice_ids = set(zone_component_ids(alice_hand))
        assert alice_ids == {"card-JD", "card-10S"}

        bob_hand = view.players["bob"].zones["hand"]
        bob_ids = set(zone_component_ids(bob_hand))
        assert bob_ids == {"card-5C", "card-9H", "card-KD"}


class TestPublicCounter:
    """Public per-player counters are visible to all."""

    def test_counters_visible(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        for viewer in ("alice", "bob"):
            view = filter_for_viewer(full_state, viewer, definition)
            for player_name in ("alice", "bob"):
                player = view.players[player_name]
                assert player.zones is not None
                score = player.zones.get("score")
                assert isinstance(
                    score, CounterState
                ), f"{player_name}'s score should be a Counter"


class TestNoLeaks:
    """Full serialization check: no hidden data appears anywhere in the player's JSON view."""

    def test_alice_view_json_no_leaks(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        json_str = view.to_json()

        # Hidden deck cards must not appear
        for card_id in ("card-2D", "card-3D", "card-4C", "card-7H"):
            assert card_id not in json_str, (
                f"SECURITY: {card_id} (hidden zone) leaked into alice's view"
            )

        # Bob's hand cards must not appear
        for card_id in ("card-5C", "card-9H", "card-KD"):
            assert card_id not in json_str, (
                f"SECURITY: {card_id} (bob's hand) leaked into alice's view"
            )

        # Alice's own cards and public cards SHOULD appear
        assert "card-JD" in json_str, "alice should see her own card-JD"
        assert "card-10S" in json_str, "alice should see her own card-10S"
        assert "card-AH" in json_str, "alice should see public card-AH"

    def test_bob_view_json_no_leaks(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "bob", definition)
        json_str = view.to_json()

        # Hidden deck cards must not appear
        for card_id in ("card-2D", "card-3D", "card-4C", "card-7H"):
            assert card_id not in json_str, (
                f"SECURITY: {card_id} (hidden zone) leaked into bob's view"
            )

        # Alice's hand cards must not appear
        for card_id in ("card-JD", "card-10S"):
            assert card_id not in json_str, (
                f"SECURITY: {card_id} (alice's hand) leaked into bob's view"
            )

        # Bob's own cards and public cards SHOULD appear
        assert "card-5C" in json_str, "bob should see his own card-5C"
        assert "card-9H" in json_str, "bob should see his own card-9H"
        assert "card-KD" in json_str, "bob should see his own card-KD"
        assert "card-AH" in json_str, "bob should see public card-AH"


class TestInvertedPrivateZone:
    """A zone private to "others" is the one zone its owner may not read.

    Indian Poker is this with one card and Hanabi is this with five, and no
    other visibility in the model can express it: "hidden" would keep the
    card from everyone and "owner" would show it to exactly the wrong
    player.
    """

    def test_owner_does_not_read_their_own_forehead(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        alice = view.players.get("alice")
        assert alice is not None and alice.zones is not None
        own = alice.zones.get("forehead")
        assert own is not None
        assert zone_component_ids(own) == []
        assert own.count == 1, "the count stays: alice knows a card is there"

    def test_every_other_seat_reads_it(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        bob = view.players.get("bob")
        assert bob is not None and bob.zones is not None
        other = bob.zones.get("forehead")
        assert other is not None
        assert set(zone_component_ids(other)) == {"card-8D"}

    def test_the_same_from_the_other_seat(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "bob", definition)
        bob = view.players.get("bob")
        alice = view.players.get("alice")
        assert bob is not None and bob.zones is not None
        assert alice is not None and alice.zones is not None
        own = bob.zones.get("forehead")
        other = alice.zones.get("forehead")
        assert own is not None and other is not None
        assert zone_component_ids(own) == []
        assert set(zone_component_ids(other)) == {"card-7D"}


class TestSeatPrivateSharedZone:
    """A shared zone private to a named seat is read by that seat alone.

    Mastermind's codemaker knows the code they set and Scotland Yard's Mr X
    knows where Mr X is. Both are shared zones naming one seat, and until
    the role was resolved they were kept from every player, including the
    one player whose secret it is.
    """

    def test_the_named_seat_reads_it(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "alice", definition)
        code = view.zones.get("secret_code")
        assert code is not None
        assert set(zone_component_ids(code)) == {"card-AC"}

    def test_every_other_seat_reads_the_count_only(self) -> None:
        vectors = load_vectors()
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        view = filter_for_viewer(full_state, "bob", definition)
        code = view.zones.get("secret_code")
        assert code is not None
        assert zone_component_ids(code) == []
        assert code.count == 1, "the count stays"

    def test_a_declared_group_is_readable_by_nobody(self) -> None:
        """The safe direction for an audience this model cannot resolve.

        The catalogue declares zones private to an audience the game's own
        hidden state picks out: ``{private: spies}`` in The Resistance,
        ``{private: werewolves}`` in Werewolf, ``{private: holder}`` in Mafia
        de Cuba. Resolving those needs the secret they protect, so the model
        keeps them from every player rather than guessing -- including from
        the players who are in the group, which is the honest answer and not
        a useful one. Delivering them is a transport's job.
        """
        vectors = load_vectors()
        vectors["game_definition"]["zones"]["secret_code"]["visibility"] = {
            "private": "spies"
        }
        vectors["game_definition"]["groups"] = {
            "spies": {"membership": "secret", "determined_by": "secret_code"}
        }
        session = build_session(vectors)
        definition = build_game_definition(vectors)
        full_state = session.to_wire_state()

        for viewer in ("alice", "bob"):
            view = filter_for_viewer(full_state, viewer, definition)
            code = view.zones.get("secret_code")
            assert code is not None
            assert zone_component_ids(code) == [], (
                f"{viewer} must not read a zone whose audience "
                f"this model cannot resolve"
            )

    def test_an_undeclared_audience_is_rejected_rather_than_hidden(self) -> None:
        """The other half of the contract, and the reason groups exist.

        Hiding an unresolvable zone is safe but silent, so a group name and a
        misspelling of ``owner`` used to be the same thing and neither was an
        error. A game could show nobody its hidden zone and pass every check.
        """
        vectors = load_vectors()
        vectors["game_definition"]["zones"]["secret_code"]["visibility"] = {
            "private": "spies"
        }
        with pytest.raises((ParseError, ValidationError), match="spies"):
            build_game_definition(vectors)


class TestRedactedCounter:
    """A counter's value is the whole of its contents.

    Power Grid's Elektro, Modern Art's money and Mafia de Cuba's stash are
    each a ``counter`` zone declared ``{private: owner}``, and for each the
    number is the secret rather than the identity of anything. A redacted
    counter therefore omits its value; it does not report zero, which a
    client would render as a real balance.
    """

    def test_a_counter_round_trips_its_value(self) -> None:
        zs = CounterState.from_dict({"zone_type": "counter", "value": 17})
        assert zs.value == 17
        assert zs.to_dict() == {"zone_type": "counter", "value": 17}

    def test_a_redacted_counter_parses_with_no_value(self) -> None:
        # This is a view a player is meant to receive, so it must not raise.
        assert CounterState.from_dict({"zone_type": "counter"}).value is None

    def test_a_redacted_counter_does_not_serialise_a_value(self) -> None:
        assert CounterState(value=None).to_dict() == {"zone_type": "counter"}

    def test_redacted_is_not_the_same_as_zero(self) -> None:
        assert CounterState.from_dict({"zone_type": "counter"}) != CounterState.from_dict(
            {"zone_type": "counter", "value": 0}
        )

    def test_zero_survives_the_round_trip(self) -> None:
        # A balance of zero is a fact about the game, not an absence.
        zs = CounterState.from_dict({"zone_type": "counter", "value": 0})
        assert zs.value == 0
        assert zs.to_dict() == {"zone_type": "counter", "value": 0}
