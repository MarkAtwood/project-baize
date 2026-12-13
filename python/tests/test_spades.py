"""Tests for Spades: 4-player partnership trick-taking with contract bidding.

Spades: 4 players in two partnerships, 52-card deck dealt entire, 13 cards
each. Spades are always trump. Each player bids the number of tricks they
expect to take; a partnership's contract is the sum of its two bids. A made
contract scores ten a trick plus one for each overtrick; a failed one loses
ten a trick. A bid of zero is nil, settled for that player alone at plus or
minus a hundred and not folded into the partnership's contract. Overtricks
accumulate as sandbags and the tenth costs a hundred points. Spades may not
be led until one has been played to a trick. Game to 500.

This is the first trick-taking definition written against the full schema --
partnerships, contract bidding and a presentation block -- so these tests
cover the mechanics a later trick-taking game would copy: trump beating the
led suit, the broken-trump lead restriction, partnership pooling, and the
three ways Spades scores (contract, nil, bags).

Tests simulate server-authority deal by placing cards into hands from a
known deck state, as the Hearts and Bridge tests do.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from baize.definition import GameDefinition, PrivateVisibility
from baize.runtime import ComponentData, ComponentId, GameSession

_GAME_PATH = Path(__file__).parent.parent.parent / "games" / "spades.json"

PLAYERS = ["North", "East", "South", "West"]
PARTNERSHIPS = {"North": "NS", "South": "NS", "East": "EW", "West": "EW"}

SUITS = ["hearts", "diamonds", "clubs", "spades"]
RANKS = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
RANK_VALUES = {r: i for i, r in enumerate(RANKS, start=2)}

GAME_TARGET = 500
BAG_LIMIT = 10
BAG_PENALTY = -100
NIL_BONUS = 100


def _load_game() -> GameDefinition:
    return GameDefinition.from_json(_GAME_PATH.read_text())


def _make_card(
    session: GameSession, suit: str, rank: str, owner: str | None = None
) -> ComponentId:
    return session.runtime.components.insert(
        ComponentData(
            id=ComponentId(0),
            string_id=f"card-{suit}-{rank}",
            component_type="card",
            owner=owner,
            properties={"suit": suit, "rank": rank},
        )
    )


@dataclass
class TrickCard:
    """A card played to a trick, with who played it."""

    player: str
    suit: str
    rank: str


class IllegalPlay(Exception):
    """A play the rules forbid, raised so tests can assert on it."""


class SpadesGame:
    """A Spades driver: bidding, trick play, and the three scorings."""

    def __init__(self) -> None:
        self.defn = _load_game()
        self.session = GameSession(self.defn)
        self.session.runtime.status = "in_progress"

        self.hands: dict[str, list[tuple[str, str]]] = {p: [] for p in PLAYERS}
        self.bids: dict[str, int] = {}
        self.tricks_won: dict[str, int] = {p: 0 for p in PLAYERS}
        self.scores: dict[str, int] = {"NS": 0, "EW": 0}
        self.sandbags: dict[str, int] = {"NS": 0, "EW": 0}

        self.current_trick: list[TrickCard] = []
        self.trick_number = 0
        self.spades_broken = False
        self.leader: str = "North"

    # -- setup ------------------------------------------------------------

    def deal(self, hands: dict[str, list[tuple[str, str]]]) -> None:
        for player, cards in hands.items():
            for suit, rank in cards:
                _make_card(self.session, suit, rank, owner=player)
            self.hands[player] = list(cards)

    def bid(self, bids: dict[str, int]) -> None:
        for player, n in bids.items():
            if not 0 <= n <= 13:
                raise ValueError(f"bid {n} out of range for {player}")
        self.bids = dict(bids)

    def contract(self, team: str) -> int:
        """The partnership's contract: the sum of its bids, nil counting zero."""
        return sum(n for p, n in self.bids.items() if PARTNERSHIPS[p] == team)

    def team_tricks(self, team: str) -> int:
        """Tricks pooled across the partnership."""
        return sum(n for p, n in self.tricks_won.items() if PARTNERSHIPS[p] == team)

    # -- play -------------------------------------------------------------

    def _led_suit(self) -> str | None:
        return self.current_trick[0].suit if self.current_trick else None

    def legal_plays(self, player: str) -> list[tuple[str, str]]:
        """Every card `player` may legally play right now."""
        hand = self.hands[player]
        led = self._led_suit()
        if led is not None:
            following = [c for c in hand if c[0] == led]
            return following if following else list(hand)
        # Leading. Spades are barred until broken, unless that is all there is.
        if not self.spades_broken:
            non_spades = [c for c in hand if c[0] != "spades"]
            if non_spades:
                return non_spades
        return list(hand)

    def play(self, player: str, suit: str, rank: str) -> None:
        card = (suit, rank)
        if card not in self.hands[player]:
            raise IllegalPlay(f"{player} does not hold {rank} of {suit}")
        if card not in self.legal_plays(player):
            led = self._led_suit()
            if led is not None:
                raise IllegalPlay(f"{player} must follow {led}")
            raise IllegalPlay("spades are not broken")
        self.hands[player].remove(card)
        self.current_trick.append(TrickCard(player, suit, rank))
        if suit == "spades":
            self.spades_broken = True

    def trick_winner(self) -> str:
        """Highest spade, else highest card of the led suit."""
        assert self.current_trick, "no trick to resolve"
        spades = [c for c in self.current_trick if c.suit == "spades"]
        contenders = spades or [
            c for c in self.current_trick if c.suit == self.current_trick[0].suit
        ]
        return max(contenders, key=lambda c: RANK_VALUES[c.rank]).player

    def resolve_trick(self) -> str:
        winner = self.trick_winner()
        self.tricks_won[winner] += 1
        self.trick_number += 1
        self.current_trick = []
        self.leader = winner
        return winner

    def play_trick(self, cards: list[tuple[str, str, str]]) -> str:
        """Play a whole trick as (player, suit, rank) in order, and resolve."""
        for player, suit, rank in cards:
            self.play(player, suit, rank)
        return self.resolve_trick()

    # -- scoring ----------------------------------------------------------

    def score_round(self) -> dict[str, int]:
        """Settle both partnerships and return the points each gained."""
        gained = {}
        for team in ("NS", "EW"):
            contract = self.contract(team)
            taken = self.team_tricks(team)
            # Nil is settled per player and is not part of the contract, so
            # a nil bidder's tricks still count toward their partner's.
            points = 0
            for player, n in self.bids.items():
                if PARTNERSHIPS[player] == team and n == 0:
                    points += NIL_BONUS if self.tricks_won[player] == 0 else -NIL_BONUS
            if taken >= contract:
                overtricks = taken - contract
                points += 10 * contract + overtricks
                self.sandbags[team] += overtricks
                if self.sandbags[team] >= BAG_LIMIT:
                    points += BAG_PENALTY
                    self.sandbags[team] -= BAG_LIMIT
            else:
                points += -10 * contract
            self.scores[team] += points
            gained[team] = points
        return gained

    def winner(self) -> str | None:
        """The partnership that has won, if the game is over."""
        if max(self.scores.values()) >= GAME_TARGET:
            return max(self.scores, key=lambda t: self.scores[t])
        if min(self.scores.values()) <= -200:
            return max(self.scores, key=lambda t: self.scores[t])
        return None


def _full_deal() -> dict[str, list[tuple[str, str]]]:
    """A deterministic deal of the whole deck, 13 each, suit by suit."""
    deck = [(s, r) for s in SUITS for r in RANKS]
    return {p: deck[i * 13 : (i + 1) * 13] for i, p in enumerate(PLAYERS)}


# ---------------------------------------------------------------------------
# The definition itself
# ---------------------------------------------------------------------------


class TestDefinition:

    def test_the_definition_loads(self) -> None:
        defn = _load_game()
        assert defn.game.name == "Spades"
        assert defn.game.players == PLAYERS

    def test_partnerships_are_declared(self) -> None:
        # Scoring is a partnership's, so the engine's team_score needs these.
        defn = _load_game()
        assert defn.partnerships == [["North", "South"], ["East", "West"]]

    def test_a_hand_is_private_to_its_owner(self) -> None:
        zone = _load_game().zones["hand"]
        assert isinstance(zone.visibility, PrivateVisibility)
        assert zone.visibility.private == "owner"
        assert zone.per_player is True

    def test_bids_are_public(self) -> None:
        # Bids are called aloud in turn; hiding them would change the game.
        assert _load_game().zones["bid"].visibility == "public"

    def test_tricks_won_is_per_player_not_per_partnership(self) -> None:
        # Nil is settled per player, so the finer grain is required even
        # though the contract is a partnership's.
        zone = _load_game().zones["tricks_won"]
        assert zone.per_player is True
        assert zone.visibility == "public"

    def test_the_deck_is_hidden(self) -> None:
        assert _load_game().zones["deck"].visibility == "hidden"

    def test_only_the_shuffle_and_deal_need_the_server(self) -> None:
        authority = _load_game().authority
        assert any("shuffle" in a for a in authority.server_only)
        assert any("deal" in a for a in authority.server_only)
        assert not any("play" in a for a in authority.server_only)

    def test_the_whole_deck_is_dealt(self) -> None:
        defn = _load_game()
        assert defn.components["card"].count == 52
        assert defn.zones["hand"].capacity == 13

    def test_presentation_places_the_hand_and_the_trick(self) -> None:
        p = _load_game().presentation
        assert p is not None
        assert p.style == "cards"
        assert p.table["hand"].arrange == "fan"
        assert p.table["hand"].seat == "self"
        assert p.table["trick"].arrange == "spread"

    def test_bidding_is_one_numeric_pick(self) -> None:
        p = _load_game().presentation
        assert p is not None and p.interaction is not None
        steps = p.interaction.sequences["bid"]
        assert len(steps) == 1
        assert steps[0].pick == "number"
        assert steps[0].range == [0, 13]

    def test_the_library_survives_a_round_trip(self) -> None:
        # The Python engine parsed `library` and never emitted it, so every
        # export silently dropped it. Spades leans on it for the scoring.
        import json

        defn = _load_game()
        assert "library" in json.loads(defn.to_json())
        assert len(defn.library) == len(json.loads(defn.to_json())["library"])


# ---------------------------------------------------------------------------
# Trick resolution
# ---------------------------------------------------------------------------


class TestTrickResolution:

    def test_highest_of_the_led_suit_wins(self) -> None:
        g = SpadesGame()
        g.deal(
            {
                "North": [("hearts", "4")],
                "East": [("hearts", "K")],
                "South": [("hearts", "7")],
                "West": [("hearts", "2")],
            }
        )
        winner = g.play_trick(
            [
                ("North", "hearts", "4"),
                ("East", "hearts", "K"),
                ("South", "hearts", "7"),
                ("West", "hearts", "2"),
            ]
        )
        assert winner == "East"

    def test_an_off_suit_discard_cannot_win(self) -> None:
        g = SpadesGame()
        g.deal(
            {
                "North": [("hearts", "4")],
                "East": [("diamonds", "A")],
                "South": [("hearts", "7")],
                "West": [("clubs", "A")],
            }
        )
        winner = g.play_trick(
            [
                ("North", "hearts", "4"),
                ("East", "diamonds", "A"),
                ("South", "hearts", "7"),
                ("West", "clubs", "A"),
            ]
        )
        assert winner == "South", "an ace of the wrong suit beats nothing"

    def test_a_low_spade_beats_the_ace_of_the_led_suit(self) -> None:
        # The whole of trump in one assertion.
        g = SpadesGame()
        g.deal(
            {
                "North": [("hearts", "A")],
                "East": [("spades", "2")],
                "South": [("hearts", "K")],
                "West": [("hearts", "3")],
            }
        )
        winner = g.play_trick(
            [
                ("North", "hearts", "A"),
                ("East", "spades", "2"),
                ("South", "hearts", "K"),
                ("West", "hearts", "3"),
            ]
        )
        assert winner == "East"

    def test_the_highest_spade_wins_when_several_are_played(self) -> None:
        g = SpadesGame()
        g.deal(
            {
                "North": [("hearts", "A")],
                "East": [("spades", "5")],
                "South": [("spades", "J")],
                "West": [("spades", "3")],
            }
        )
        winner = g.play_trick(
            [
                ("North", "hearts", "A"),
                ("East", "spades", "5"),
                ("South", "spades", "J"),
                ("West", "spades", "3"),
            ]
        )
        assert winner == "South"

    def test_a_led_spade_is_resolved_as_trump_and_as_the_led_suit_alike(self) -> None:
        g = SpadesGame()
        g.deal(
            {
                "North": [("spades", "9")],
                "East": [("spades", "Q")],
                "South": [("hearts", "A")],
                "West": [("spades", "4")],
            }
        )
        g.spades_broken = True
        winner = g.play_trick(
            [
                ("North", "spades", "9"),
                ("East", "spades", "Q"),
                ("South", "hearts", "A"),
                ("West", "spades", "4"),
            ]
        )
        assert winner == "East"

    def test_the_winner_leads_the_next_trick(self) -> None:
        g = SpadesGame()
        g.deal(
            {
                "North": [("hearts", "4")],
                "East": [("hearts", "K")],
                "South": [("hearts", "7")],
                "West": [("hearts", "2")],
            }
        )
        g.play_trick(
            [
                ("North", "hearts", "4"),
                ("East", "hearts", "K"),
                ("South", "hearts", "7"),
                ("West", "hearts", "2"),
            ]
        )
        assert g.leader == "East"


# ---------------------------------------------------------------------------
# Following suit, and the broken-spades lead
# ---------------------------------------------------------------------------


class TestLegalPlays:

    def test_a_player_holding_the_led_suit_must_follow(self) -> None:
        g = SpadesGame()
        g.deal({"North": [("hearts", "4")], "East": [("hearts", "9"), ("clubs", "A")]})
        g.play("North", "hearts", "4")
        assert g.legal_plays("East") == [("hearts", "9")]
        with pytest.raises(IllegalPlay, match="follow hearts"):
            g.play("East", "clubs", "A")

    def test_a_void_player_may_play_anything(self) -> None:
        g = SpadesGame()
        g.deal({"North": [("hearts", "4")], "East": [("clubs", "A"), ("spades", "2")]})
        g.play("North", "hearts", "4")
        assert set(g.legal_plays("East")) == {("clubs", "A"), ("spades", "2")}

    def test_spades_cannot_be_led_before_they_are_broken(self) -> None:
        g = SpadesGame()
        g.deal({"North": [("spades", "A"), ("hearts", "3")]})
        assert g.legal_plays("North") == [("hearts", "3")]
        with pytest.raises(IllegalPlay, match="not broken"):
            g.play("North", "spades", "A")

    def test_spades_may_be_led_once_broken(self) -> None:
        g = SpadesGame()
        g.deal({"North": [("spades", "A"), ("hearts", "3")]})
        g.spades_broken = True
        assert ("spades", "A") in g.legal_plays("North")

    def test_a_hand_of_only_spades_may_lead_one(self) -> None:
        # Otherwise the holder could not play at all.
        g = SpadesGame()
        g.deal({"North": [("spades", "A"), ("spades", "3")]})
        assert set(g.legal_plays("North")) == {("spades", "A"), ("spades", "3")}

    def test_playing_a_spade_off_suit_breaks_them(self) -> None:
        g = SpadesGame()
        g.deal({"North": [("hearts", "4")], "East": [("spades", "2")]})
        assert not g.spades_broken
        g.play("North", "hearts", "4")
        g.play("East", "spades", "2")
        assert g.spades_broken

    def test_a_card_not_held_cannot_be_played(self) -> None:
        g = SpadesGame()
        g.deal({"North": [("hearts", "4")]})
        with pytest.raises(IllegalPlay, match="does not hold"):
            g.play("North", "spades", "A")


# ---------------------------------------------------------------------------
# Contract scoring
# ---------------------------------------------------------------------------


class TestContractScoring:

    @staticmethod
    def _round(bids: dict[str, int], tricks: dict[str, int]) -> SpadesGame:
        g = SpadesGame()
        g.bid(bids)
        g.tricks_won = dict(tricks)
        return g

    def test_the_contract_is_the_sum_of_the_partners_bids(self) -> None:
        g = self._round({"North": 4, "South": 3, "East": 3, "West": 3}, {})
        assert g.contract("NS") == 7
        assert g.contract("EW") == 6

    def test_tricks_are_pooled_across_the_partnership(self) -> None:
        g = self._round(
            {"North": 4, "South": 3, "East": 3, "West": 3},
            {"North": 5, "South": 2, "East": 4, "West": 2},
        )
        assert g.team_tricks("NS") == 7
        assert g.team_tricks("EW") == 6

    def test_a_made_contract_scores_ten_a_trick(self) -> None:
        g = self._round(
            {"North": 4, "South": 3, "East": 3, "West": 3},
            {"North": 4, "South": 3, "East": 3, "West": 3},
        )
        assert g.score_round()["NS"] == 70

    def test_an_overtrick_is_worth_one_point_and_one_bag(self) -> None:
        g = self._round(
            {"North": 4, "South": 3, "East": 3, "West": 3},
            {"North": 5, "South": 3, "East": 3, "West": 2},
        )
        assert g.score_round()["NS"] == 71
        assert g.sandbags["NS"] == 1

    def test_a_failed_contract_loses_ten_a_trick(self) -> None:
        g = self._round(
            {"North": 5, "South": 4, "East": 2, "West": 2},
            {"North": 3, "South": 3, "East": 4, "West": 3},
        )
        assert g.score_round()["NS"] == -90, "nine bid, six taken, set"

    def test_a_set_partnership_takes_no_bags(self) -> None:
        g = self._round(
            {"North": 5, "South": 4, "East": 2, "West": 2},
            {"North": 3, "South": 3, "East": 4, "West": 3},
        )
        g.score_round()
        assert g.sandbags["NS"] == 0

    def test_exactly_making_the_contract_takes_no_bags(self) -> None:
        g = self._round(
            {"North": 4, "South": 3, "East": 3, "West": 3},
            {"North": 4, "South": 3, "East": 3, "West": 3},
        )
        g.score_round()
        assert g.sandbags["NS"] == 0


# ---------------------------------------------------------------------------
# Nil
# ---------------------------------------------------------------------------


class TestNil:

    @staticmethod
    def _round(bids: dict[str, int], tricks: dict[str, int]) -> SpadesGame:
        g = SpadesGame()
        g.bid(bids)
        g.tricks_won = dict(tricks)
        return g

    def test_a_made_nil_is_worth_a_hundred(self) -> None:
        g = self._round(
            {"North": 0, "South": 7, "East": 3, "West": 3},
            {"North": 0, "South": 7, "East": 3, "West": 3},
        )
        # Contract is South's seven alone; North's nil adds a hundred.
        assert g.score_round()["NS"] == 70 + NIL_BONUS

    def test_a_failed_nil_costs_a_hundred(self) -> None:
        g = self._round(
            {"North": 0, "South": 7, "East": 3, "West": 3},
            {"North": 1, "South": 7, "East": 3, "West": 2},
        )
        # The contract is still made -- North's trick is an overtrick on it --
        # but the nil is broken.
        assert g.score_round()["NS"] == 70 + 1 - NIL_BONUS

    def test_a_nil_bidder_contributes_nothing_to_the_contract(self) -> None:
        g = self._round({"North": 0, "South": 7, "East": 3, "West": 3}, {})
        assert g.contract("NS") == 7, "nil counts zero, not as a trick"

    def test_a_nil_bidders_tricks_still_count_for_the_partnership(self) -> None:
        # This is the cruelty of nil: the trick that breaks it also helps
        # make the partnership's contract.
        g = self._round(
            {"North": 0, "South": 6, "East": 4, "West": 3},
            {"North": 1, "South": 5, "East": 4, "West": 3},
        )
        assert g.team_tricks("NS") == 6
        assert g.score_round()["NS"] == 60 - NIL_BONUS

    def test_both_partners_may_bid_nil(self) -> None:
        g = self._round(
            {"North": 0, "South": 0, "East": 7, "West": 6},
            {"North": 0, "South": 0, "East": 7, "West": 6},
        )
        assert g.contract("NS") == 0
        assert g.score_round()["NS"] == 2 * NIL_BONUS

    def test_a_double_nil_broken_by_one_partner_loses_only_that_nil(self) -> None:
        g = self._round(
            {"North": 0, "South": 0, "East": 7, "West": 5},
            {"North": 1, "South": 0, "East": 7, "West": 5},
        )
        # Contract of zero is made with one overtrick; one nil up, one down.
        assert g.score_round()["NS"] == 1 + NIL_BONUS - NIL_BONUS


# ---------------------------------------------------------------------------
# Sandbags
# ---------------------------------------------------------------------------


class TestSandbags:

    def test_bags_accumulate_across_rounds(self) -> None:
        g = SpadesGame()
        for _ in range(3):
            g.bid({"North": 3, "South": 3, "East": 3, "West": 3})
            g.tricks_won = {"North": 4, "South": 3, "East": 3, "West": 3}
            g.score_round()
        assert g.sandbags["NS"] == 3

    def test_the_tenth_bag_costs_a_hundred_and_resets_the_count(self) -> None:
        g = SpadesGame()
        g.sandbags["NS"] = 9
        g.bid({"North": 3, "South": 3, "East": 3, "West": 4})
        g.tricks_won = {"North": 4, "South": 3, "East": 3, "West": 3}
        gained = g.score_round()
        # Six bid, seven taken: sixty for the contract, one for the overtrick,
        # and the tenth bag takes a hundred back.
        assert gained["NS"] == 60 + 1 + BAG_PENALTY
        assert g.sandbags["NS"] == 0

    def test_bags_beyond_ten_carry_over(self) -> None:
        g = SpadesGame()
        g.sandbags["NS"] = 9
        g.bid({"North": 2, "South": 2, "East": 4, "West": 5})
        g.tricks_won = {"North": 4, "South": 3, "East": 3, "West": 3}
        g.score_round()
        # Four bid, seven taken: three bags on top of nine is twelve, less
        # the ten just paid for.
        assert g.sandbags["NS"] == 2


# ---------------------------------------------------------------------------
# A whole round, and the end of the game
# ---------------------------------------------------------------------------


class TestWholeRound:

    def test_thirteen_tricks_consume_every_card(self) -> None:
        g = SpadesGame()
        g.deal(_full_deal())
        assert sum(len(h) for h in g.hands.values()) == 52
        # Each player holds one suit in this deal, so every trick is led and
        # followed by whoever holds that suit; play them out by brute force.
        for _ in range(13):
            leader = g.leader
            order = [leader] + [
                PLAYERS[(PLAYERS.index(leader) + i) % 4] for i in (1, 2, 3)
            ]
            for player in order:
                legal = g.legal_plays(player)
                assert legal, f"{player} has no legal play"
                suit, rank = legal[0]
                g.play(player, suit, rank)
            g.resolve_trick()
        assert g.trick_number == 13
        assert sum(len(h) for h in g.hands.values()) == 0
        assert sum(g.tricks_won.values()) == 13

    def test_the_partnership_reaching_five_hundred_wins(self) -> None:
        g = SpadesGame()
        g.scores = {"NS": 505, "EW": 300}
        assert g.winner() == "NS"

    def test_nobody_wins_before_five_hundred(self) -> None:
        g = SpadesGame()
        g.scores = {"NS": 499, "EW": 300}
        assert g.winner() is None

    def test_a_partnership_driven_below_minus_two_hundred_ends_the_game(self) -> None:
        # Bag penalties and set contracts can sink one side faster than the
        # other climbs, so the floor ends it too.
        g = SpadesGame()
        g.scores = {"NS": -210, "EW": 180}
        assert g.winner() == "EW"

    def test_a_bid_outside_zero_to_thirteen_is_refused(self) -> None:
        g = SpadesGame()
        with pytest.raises(ValueError, match="out of range"):
            g.bid({"North": 14, "South": 0, "East": 0, "West": 0})
