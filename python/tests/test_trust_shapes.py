"""Each new game is in the catalog for a trust shape nothing else covered.

The catalog had sixty-four definitions and no game that voted, held a
hidden role, or aggregated secret inputs. Twelve games were added to fill
that gap, and each one earns its place by needing an operation the others
do not. These tests pin that reason down: they assert the zone
visibilities and the authority entries that make each game worth having,
so that an edit which quietly turns a secret ballot into a public vote,
or a per-player hidden deck into a private one, fails here rather than
silently removing the only example of its kind.

The last class asserts the catalog-wide invariants: that each distinctive
shape has at least one game, and that the two shapes with exactly one
game before (an inverted deal, an audience defined by hidden state) now
have more than one.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baize.definition import GameDefinition, PrivateVisibility

GAMES_DIR = Path(__file__).resolve().parent.parent.parent / "games"

# The games added for their trust shape, and nothing else in these tests.
NEW_GAMES = [
    "the-resistance",
    "werewolf",
    "coup",
    "cheat",
    "dominion",
    "sushi-go",
    "modern-art",
    "red-black",
    "zendo",
    "pit",
    "love-letter",
    "indian-poker",
]


def load(name: str) -> GameDefinition:
    """Parse games/<name>.json, schema validation included."""
    return GameDefinition.from_json((GAMES_DIR / name).with_suffix(".json").read_text())


def private_to(definition: GameDefinition, zone: str) -> str:
    """The role a zone is private to, or "" if it is public or hidden."""
    visibility = definition.zones[zone].visibility
    return visibility.private if isinstance(visibility, PrivateVisibility) else ""


def all_games() -> list[GameDefinition]:
    """Every definition in games/."""
    return [load(path.stem) for path in sorted(GAMES_DIR.glob("*.json"))]


# ---------------------------------------------------------------------------
# Every new game parses, validates and declares its authority
# ---------------------------------------------------------------------------


class TestEveryNewGameLoads:
    @pytest.mark.parametrize("name", NEW_GAMES)
    def test_parses_and_validates(self, name: str) -> None:
        definition = load(name)
        assert definition.game.name
        assert definition.end_conditions
        assert definition.game.information == "imperfect", (
            "every game added here has hidden state; a perfect-information "
            "game would not be exercising a trust service"
        )

    @pytest.mark.parametrize("name", NEW_GAMES)
    def test_declares_what_needs_trust(self, name: str) -> None:
        authority = load(name).authority
        assert authority.server_only, "a game with hidden state needs some authority"
        assert all(entry.strip() for entry in authority.server_only)
        assert all(entry.strip() for entry in authority.client_verifiable)

    @pytest.mark.parametrize("name", NEW_GAMES)
    def test_every_zone_that_hides_something_says_why(self, name: str) -> None:
        # A public scoreboard needs no explanation. A zone that hides
        # something is a demand on a trust service, and the definition is
        # where the reason for it belongs.
        raw = json.loads((GAMES_DIR / name).with_suffix(".json").read_text())
        unexplained = [
            zone
            for zone, body in raw["zones"].items()
            if body["visibility"] != "public" and not body.get("note")
        ]
        assert not unexplained, f"zones that hide something with no note: {unexplained}"


# ---------------------------------------------------------------------------
# The shape each game was added for
# ---------------------------------------------------------------------------


class TestSecretRolesAndBallots:
    """The Resistance and Werewolf: a secret assignment, then a tally."""

    def test_roles_are_dealt_one_per_seat_and_privately(self) -> None:
        for name in ("the-resistance", "werewolf"):
            definition = load(name)
            assert private_to(definition, "role") == "owner"
            assert definition.zones["role"].per_player is True
            assert "deal_roles" in definition.authority.server_only

    def test_an_audience_is_defined_by_the_deal_not_by_a_seat(self) -> None:
        # The minions know each other, and which seats those are follows from
        # the deal. No other game names an audience this way.
        assert private_to(load("the-resistance"), "spy_roster") == "spies"
        assert private_to(load("the-resistance"), "merlin_knowledge") == "merlin"
        assert private_to(load("werewolf"), "pack_roster") == "werewolves"

    def test_the_mission_is_a_tally_and_the_vote_is_a_reveal(self) -> None:
        definition = load("the-resistance")
        # Both are submitted in secret.
        assert private_to(definition, "team_vote") == "owner"
        assert private_to(definition, "mission_card") == "owner"
        # Only the mission needs the count without the authorship, so only
        # the mission tally is held by the service.
        assert "tally_mission_cards" in definition.authority.server_only
        assert "reveal_votes" in definition.authority.client_verifiable

    def test_the_lynch_vote_is_counted_without_attribution(self) -> None:
        definition = load("werewolf")
        assert private_to(definition, "lynch_vote") == "owner"
        assert "tally_lynch_vote" in definition.authority.server_only

    def test_the_seer_queries_another_players_private_zone(self) -> None:
        definition = load("werewolf")
        assert private_to(definition, "seer_notebook") == "owner"
        assert definition.zones["seer_notebook"].per_player is True
        assert "seer_look" in definition.authority.server_only


class TestClaimAndChallenge:
    """Coup and Cheat: assert something hidden, then be challenged."""

    def test_coup_reveals_one_card_and_returns_it_to_the_deck(self) -> None:
        definition = load("coup")
        assert private_to(definition, "influence") == "owner"
        assert definition.zones["influence"].capacity == 2
        assert definition.zones["revealed"].visibility == "public"
        assert "resolve_challenge" in definition.authority.server_only
        assert "exchange" in definition.authority.server_only

    def test_coup_opens_a_window_for_the_other_players(self) -> None:
        window = load("coup").triggers["challenge_a_claim"].claim_window
        assert window.eligible == "all_except_current"
        assert "challenge" in window.actions
        assert window.default == "pass"

    def test_cheat_reveals_one_play_and_leaves_the_pile_closed(self) -> None:
        definition = load("cheat")
        assert definition.zones["pile"].visibility == "hidden"
        assert definition.zones["last_play"].visibility == "hidden", (
            "the last play is kept separable so a challenge can open exactly "
            "those cards"
        )
        assert definition.zones["claim"].visibility == "public"
        assert "resolve_call" in definition.authority.server_only

    def test_cheat_opens_a_window_on_every_play(self) -> None:
        trigger = load("cheat").triggers["call_cheat"]
        assert trigger.on_action == "play_cards"
        assert trigger.claim_window.actions == ["call_cheat", "pass"]


class TestHiddenZonesThatBelongToSomeone:
    """Dominion: a deck its owner may not see."""

    def test_the_deck_is_hidden_and_per_player(self) -> None:
        deck = load("dominion").zones["deck"]
        assert deck.visibility == "hidden", (
            "hidden rather than private to the owner: the owner knows the "
            "contents and must not know the order"
        )
        assert deck.per_player is True

    def test_the_discard_is_public_so_the_reshuffle_is_the_secret(self) -> None:
        definition = load("dominion")
        assert definition.zones["discard"].visibility == "public"
        assert definition.zones["discard"].per_player is True
        assert "reshuffle" in definition.authority.server_only


class TestPrivateCardsThatChangeHands:
    """Sushi Go, Love Letter and Indian Poker: a deal to someone else."""

    def test_sushi_go_passes_a_whole_private_hand_on(self) -> None:
        definition = load("sushi-go")
        assert private_to(definition, "hand") == "owner"
        assert "pass_hands" in definition.authority.server_only
        assert any(phase.name == "pass_hands" for phase in definition.phases)

    def test_love_letter_looks_at_a_hand_and_compares_two(self) -> None:
        definition = load("love-letter")
        assert private_to(definition, "hand") == "owner"
        assert "priest_look" in definition.authority.server_only
        assert "baron_compare" in definition.authority.server_only, (
            "the only operation in the catalog whose natural form is a "
            "comparison that publishes neither value"
        )

    def test_love_letter_sets_a_card_aside_for_nobody(self) -> None:
        definition = load("love-letter")
        assert definition.zones["aside"].visibility == "hidden"
        assert definition.zones["burned"].visibility == "public"
        assert "set_aside(1)" in definition.authority.server_only

    def test_indian_poker_deals_to_everyone_but_the_holder(self) -> None:
        definition = load("indian-poker")
        assert private_to(definition, "forehead") == "others"
        assert definition.zones["forehead"].per_player is True
        assert "deal_to_forehead(1)" in definition.authority.server_only


class TestHiddenQuantitiesAndAggregates:
    """Modern Art and Red-Black: secret numbers rather than secret cards."""

    def test_money_is_a_private_counter(self) -> None:
        definition = load("modern-art")
        money = definition.zones["money"]
        assert money.zone_type == "counter"
        assert private_to(definition, "money") == "owner", (
            "a hidden quantity rather than a hidden identity"
        )
        assert private_to(definition, "sealed_bid") == "owner"

    def test_the_open_auction_is_the_part_that_needs_a_server(self) -> None:
        assert "open_auction" in load("modern-art").authority.server_only

    def test_red_black_holds_only_an_aggregate(self) -> None:
        definition = load("red-black")
        assert private_to(definition, "choice") == "owner"
        assert definition.zones["tally"].visibility == "public"
        assert "tally_choices" in definition.authority.server_only
        # Nothing is dealt and nothing is shuffled: the aggregate is the
        # whole of the trust this game needs.
        assert not [
            entry
            for entry in definition.authority.server_only
            if "deal" in entry or "shuffle" in entry
        ]


class TestHiddenRules:
    """Zendo: the hidden state is a predicate."""

    def test_the_rule_is_private_to_a_named_seat(self) -> None:
        definition = load("zendo")
        assert private_to(definition, "rule") == "master"
        players = definition.game.players
        assert isinstance(players, list), "named seats, not a player range"
        assert "master" in players

    def test_the_rule_comes_from_a_deck_so_a_marking_is_checkable(self) -> None:
        definition = load("zendo")
        assert definition.zones["rule_deck"].visibility == "hidden"
        assert "mark_koan" in definition.authority.server_only
        assert definition.zones["koans"].visibility == "public"


class TestTheBoundary:
    """Pit is in the catalog as the case that needs a trusted server."""

    def test_the_outcome_turns_on_who_acted_first(self) -> None:
        definition = load("pit")
        assert definition.turn_order.type == "simultaneous"
        assert "first_ring_wins" in definition.authority.server_only
        assert "sequence_offers" in definition.authority.server_only
        assert "matched_trade" in definition.authority.server_only

    def test_only_the_deal_is_ordinary(self) -> None:
        definition = load("pit")
        assert private_to(definition, "hand") == "owner"
        assert any("deal(" in entry for entry in definition.authority.server_only)


# ---------------------------------------------------------------------------
# Catalog-wide invariants
# ---------------------------------------------------------------------------


class TestCatalogCoverage:
    """No distinctive trust shape rests on a single definition."""

    def test_an_inverted_deal_has_more_than_one_game(self) -> None:
        # Hanabi was the only {private: others} zone in the catalog, which
        # made the hardest gap in the deal profile rest on one data point.
        games = [
            definition.game.name
            for definition in all_games()
            if any(
                isinstance(zone.visibility, PrivateVisibility)
                and zone.visibility.private == "others"
                for zone in definition.zones.values()
            )
        ]
        assert len(games) >= 2, games

    def test_an_audience_defined_by_hidden_state_has_more_than_one_game(self) -> None:
        # A zone private to neither its owner nor everyone else, but to a set
        # of seats that the game's own hidden state picks out.
        named = {"owner", "others"}
        games = [
            definition.game.name
            for definition in all_games()
            if any(
                isinstance(zone.visibility, PrivateVisibility)
                and zone.visibility.private not in named
                for zone in definition.zones.values()
            )
        ]
        assert len(games) >= 2, games

    def test_some_game_needs_only_an_aggregate(self) -> None:
        aggregating = [
            definition.game.name
            for definition in all_games()
            if definition.authority.server_only
            and not [
                entry
                for entry in definition.authority.server_only
                if "deal" in entry or "shuffle" in entry or "roll" in entry
            ]
            and any(
                isinstance(zone.visibility, PrivateVisibility)
                for zone in definition.zones.values()
            )
        ]
        assert aggregating, "no game exercises an aggregate over secret inputs"

    def test_some_game_hides_a_zone_from_its_own_owner(self) -> None:
        owned_but_hidden = [
            definition.game.name
            for definition in all_games()
            if any(
                zone.visibility == "hidden" and zone.per_player
                for zone in definition.zones.values()
            )
        ]
        assert owned_but_hidden, "no game has a per-player hidden zone"

    def test_some_game_hides_a_quantity_rather_than_an_identity(self) -> None:
        hidden_counters = [
            definition.game.name
            for definition in all_games()
            if any(
                zone.zone_type == "counter"
                and isinstance(zone.visibility, PrivateVisibility)
                for zone in definition.zones.values()
            )
        ]
        assert hidden_counters, "no game has a private counter"
