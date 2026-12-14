"""Visibility model tests for the Python engine.

Builds the state described by ``tests/vectors/visibility.json`` and asserts
the filter's behaviour case by case. The filter under test is
``baize.visibility.filter_for_viewer``, the one the package ships: this file
used to define its own copy, which had already drifted -- it still cloned a
private counter's value through unchanged, the leak the Rust engine was fixed
for. A second copy of the filter is the bug, so there is now one.

The shared vectors' own ``test_cases`` are executed by
``tests/test_vectors_visibility.py``, against both engines.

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

from baize.definition import GameDefinition, PrivateVisibility, Zone  # noqa: E402
from baize.error import ParseError, ValidationError  # noqa: E402
from baize.state import (  # noqa: E402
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
from baize.visibility import (  # noqa: E402
    filter_for_viewer,
    private_role_admits,
    redacted_zone,
    zone_component_count,
)
from vector_fixtures import (  # noqa: E402
    build_game_definition,
    build_session,
    load_vectors,
    zone_component_ids,
)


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
        # Added rather than assigned: the shared definition already declares
        # a group, and replacing the block would leave the zone private to it
        # pointing at nothing.
        vectors["game_definition"].setdefault("groups", {})["spies"] = {
            "membership": "secret",
            "determined_by": "secret_code",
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
            assert code.count is None, (
                f"{viewer} must not be told the size of a zone whose audience "
                f"this model cannot resolve either: for Mafia de Cuba's box "
                f"and Werewolf's night_target the size is the secret"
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
