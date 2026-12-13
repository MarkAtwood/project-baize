"""The authority grammar, and the reference check it exists to support.

An authority entry is one of two things. An operation is a verb and
parenthesised arguments; a capability is a bare name for an aspect of the
game whose verifiability is being claimed. Only operations have references,
and before this check nothing resolved them: ``games/root.json`` listed
``roll(battle_dice)`` for as long as no ``battle_dice`` existed, because the
test covering it asserted that some entry contained "roll".
"""

from __future__ import annotations

import glob
import json
import os

import pytest

from baize.definition import Authority, GameDefinition
from baize.error import ValidationError

GAMES = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "..", "games", "*.json")))


class TestParsing:
    def test_a_bare_name_is_a_capability_with_no_arguments(self) -> None:
        assert Authority.parse_entry("battle_resolution") == ("battle_resolution", [])

    def test_an_operation_yields_its_verb_and_arguments(self) -> None:
        assert Authority.parse_entry("deal(draw_deck, hand, 2)") == (
            "deal",
            ["draw_deck", "hand", "2"],
        )

    def test_a_named_argument_yields_its_value_not_its_label(self) -> None:
        # count is part of the verb's shape, not a reference to anything.
        assert Authority.parse_entry("draw(deck, hand, count:1)")[1] == [
            "deck",
            "hand",
            "1",
        ]

    def test_a_flow_yields_both_ends(self) -> None:
        assert Authority.parse_entry("move(checker, bar -> board)")[1] == [
            "checker",
            "bar",
            "board",
        ]

    def test_a_path_stays_whole_and_resolves_by_its_head(self) -> None:
        assert Authority.parse_entry("resolve_fire(board/cell)")[1] == ["board/cell"]

    def test_a_wasm_verb_keeps_its_prefix(self) -> None:
        assert Authority.parse_entry("wasm:score_features(board)") == (
            "wasm:score_features",
            ["board"],
        )

    def test_an_empty_argument_list_is_an_operation_with_no_arguments(self) -> None:
        assert Authority.parse_entry("fold()") == ("fold", [])

    @pytest.mark.parametrize("literal", ["2", "30", "2d6", "1d20"])
    def test_counts_and_dice_are_literals(self, literal: str) -> None:
        assert Authority._is_literal(literal)

    @pytest.mark.parametrize("reference", ["deck", "board", "d_deck", "hand2"])
    def test_names_are_not_literals(self, reference: str) -> None:
        assert not Authority._is_literal(reference)


class TestReferenceCheck:
    def _authority(self, **kw: object) -> Authority:
        base: dict[str, object] = {"server_only": [], "client_verifiable": []}
        base.update(kw)
        return Authority.from_dict(base)  # type: ignore[arg-type]

    def test_a_resolvable_argument_passes(self) -> None:
        self._authority(server_only=["shuffle(deck)"]).check_references({"deck"})

    def test_a_name_that_resolves_to_nothing_is_rejected(self) -> None:
        # This is the Root bug exactly: the component did not exist.
        with pytest.raises(ValidationError, match="battle_dice"):
            self._authority(server_only=["roll(battle_dice)"]).check_references({"map"})

    def test_a_declared_parameter_passes(self) -> None:
        self._authority(
            client_verifiable=["claim(route)"], parameters=["route"]
        ).check_references({"routes"})

    def test_an_undeclared_parameter_is_rejected(self) -> None:
        # Without the parameters list a typo and a parameter look alike, which
        # is why declaring them is what gives the check teeth.
        with pytest.raises(ValidationError, match="route"):
            self._authority(client_verifiable=["claim(route)"]).check_references({"routes"})

    def test_a_path_resolves_by_its_head(self) -> None:
        self._authority(server_only=["resolve_fire(board/cell)"]).check_references({"board"})

    def test_a_path_whose_head_resolves_to_nothing_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="grid"):
            self._authority(server_only=["resolve_fire(grid/cell)"]).check_references({"board"})

    def test_literals_need_no_declaration(self) -> None:
        self._authority(server_only=["deal(deck, hand, 2)", "roll(2d6)"]).check_references(
            {"deck", "hand"}
        )

    def test_capabilities_carry_no_references_to_check(self) -> None:
        self._authority(client_verifiable=["battle_resolution", "scoring"]).check_references(set())

    def test_all_three_lists_are_checked(self) -> None:
        with pytest.raises(ValidationError, match="nowhere"):
            self._authority(wasm_required=["wasm:score(nowhere)"]).check_references({"board"})


class TestTheCorpusHolds:
    @pytest.mark.parametrize("path", GAMES, ids=lambda p: os.path.basename(p)[:-5])
    def test_every_authority_reference_resolves(self, path: str) -> None:
        defn = GameDefinition.from_json(open(path).read())
        known = set(defn.zones) | set(defn.components)
        if isinstance(defn.game.players, list):
            known |= set(defn.game.players)
        defn.authority.check_references(known)

    @pytest.mark.parametrize("path", GAMES, ids=lambda p: os.path.basename(p)[:-5])
    def test_every_server_action_is_named_in_authority(self, path: str) -> None:
        # Twenty phases across the corpus declared a server_action that
        # appeared in no authority list. validate() is what now reports it.
        GameDefinition.from_json(open(path).read()).validate()

    def test_no_game_declares_a_parameter_it_does_not_use(self) -> None:
        # A stale parameter is a hole in the check: it silently permits a
        # typo that happens to match it.
        stale = {}
        for path in GAMES:
            d = json.load(open(path))
            a = d.get("authority", {})
            declared = set(a.get("parameters", []))
            if not declared:
                continue
            used = {
                atom.split("/")[0]
                for key in ("server_only", "client_verifiable", "wasm_required")
                for e in a.get(key, [])
                for atom in Authority.parse_entry(e)[1]
            }
            if declared - used:
                stale[os.path.basename(path)[:-5]] = sorted(declared - used)
        assert not stale, f"parameters declared but never used: {stale}"
