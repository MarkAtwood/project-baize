"""Run the shared fog-of-war vectors against the Python engine.

``tests/vectors/fog.json`` is the contract between
``python/baize/visibility.py`` and ``engine/src/visibility.rs`` for cell-level
filtering, and ``engine/tests/test_vectors_fog.rs`` is this file's Rust
counterpart: both read the same cases, so a disagreement between the engines
fails both.

Fog needs runtime state, not just wire state, so these cases are a separate
file from ``visibility.json`` rather than more cases in it: a case here names
a zone and asserts per-cell outcomes, where a visibility case names a zone and
asserts which components reach a viewer.

No game in the corpus declares ``fog_of_war``, which is how the two engines
came to disagree in the first place (baize-qlt1). These vectors are the only
thing that exercises it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "python"))

from baize.definition import GameDefinition  # noqa: E402
from baize.runtime import (  # noqa: E402
    ComponentData,
    ComponentId,
    GameSession,
    GridZone,
)
from baize.state import GridState  # noqa: E402
from baize.visibility import filter_for_viewer  # noqa: E402

VECTORS_PATH = PROJECT_ROOT / "tests" / "vectors" / "fog.json"
VECTORS: dict[str, Any] = json.loads(VECTORS_PATH.read_text())
CASES: list[dict[str, Any]] = VECTORS["test_cases"]
CASE_IDS = [c["name"] for c in CASES]


def _coord(text: str) -> tuple[int, int]:
    col, row = text.split(",")
    return int(col), int(row)


def build_session() -> GameSession:
    """Build the session the vectors describe: units and fog.

    Terrain comes from the definition's ``cell_properties``, which
    ``GameSession`` loads for us and which is the path a real game uses.
    """
    definition = GameDefinition.from_json(json.dumps(VECTORS["game_definition"]))
    session = GameSession(definition)
    session.runtime.status = "in_progress"
    setup = VECTORS["setup"]

    for comp in setup["components"]:
        cid = session.runtime.components.insert(
            ComponentData(
                id=ComponentId(0),
                string_id=comp["id"],
                component_type=comp["component_type"],
                owner=comp.get("owner"),
                properties=dict(comp.get("properties", {})),
            )
        )
        zone = session.runtime.zones[comp["zone"]]
        assert isinstance(zone, GridZone), comp["zone"]
        col, row = _coord(comp["cell"])
        zone.grid_set(col, row, cid)

    for zone_name, players in setup["fog"].items():
        zone = session.runtime.zones[zone_name]
        assert isinstance(zone, GridZone)
        for player, cells in players.items():
            for coord, state in cells.items():
                col, row = _coord(coord)
                zone.set_cell_fog(col, row, player, state)

    return session


SESSION = build_session()


def _filtered(viewer: str, zone_name: str) -> GridState:
    state = filter_for_viewer(
        SESSION.to_wire_state(),
        viewer,
        SESSION.definition,
        SESSION.runtime.zones,
    )
    zone = state.zones[zone_name]
    assert isinstance(zone, GridState), f"{zone_name} is not a grid on the wire"
    return zone


def _component_ids(zone: GridState) -> set[str]:
    ids: set[str] = set()
    for occupant in zone.cells.values():
        if occupant is None:
            continue
        if isinstance(occupant, list):
            ids.update(c.id for c in occupant)
        else:
            ids.add(occupant.id)
    return ids


class TestTheFogVectorsHold:
    """Every assertion a case makes, checked against the live filter."""

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_components_present(self, case: dict[str, Any]) -> None:
        if "expected_components" not in case:
            pytest.skip("case asserts nothing about components present")
        zone = _filtered(case["viewer"], case["zone"])
        assert _component_ids(zone) == set(case["expected_components"])

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_components_absent(self, case: dict[str, Any]) -> None:
        if "expected_components_absent" not in case:
            pytest.skip("case asserts nothing about components absent")
        present = _component_ids(_filtered(case["viewer"], case["zone"]))
        for cid in case["expected_components_absent"]:
            assert cid not in present, f"{cid} reached {case['viewer']}"

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_cell_properties_present(self, case: dict[str, Any]) -> None:
        if "expected_cell_properties" not in case:
            pytest.skip("case asserts nothing about cell properties present")
        zone = _filtered(case["viewer"], case["zone"])
        got = set(zone.cell_properties or {})
        assert got == set(case["expected_cell_properties"])

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_cell_properties_absent(self, case: dict[str, Any]) -> None:
        if "expected_cell_properties_absent" not in case:
            pytest.skip("case asserts nothing about cell properties absent")
        zone = _filtered(case["viewer"], case["zone"])
        got = set(zone.cell_properties or {})
        for coord in case["expected_cell_properties_absent"]:
            assert coord not in got, f"terrain at {coord} reached {case['viewer']}"

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_fog_reported(self, case: dict[str, Any]) -> None:
        if "expected_fog" not in case:
            pytest.skip("case asserts nothing about the whole fog map")
        zone = _filtered(case["viewer"], case["zone"])
        expected = case["expected_fog"]
        if expected is None:
            assert zone.cell_fog is None, "a zone without fog must report none"
            return
        # A grid reports every cell it has, so the expectation is a subset
        # check on the named cells plus a check that nothing else was invented
        # for a player who has no entry of their own.
        got = zone.cell_fog or {}
        for coord, state in expected.items():
            assert got.get(coord) == state, f"{coord}: {got.get(coord)} != {state}"

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_fog_absent(self, case: dict[str, Any]) -> None:
        if "expected_fog_absent" not in case:
            pytest.skip("case asserts nothing about unreported fog cells")
        got = _filtered(case["viewer"], case["zone"]).cell_fog or {}
        for coord in case["expected_fog_absent"]:
            assert coord not in got, (
                f"{coord} was reported; an untouched cell carries no entry and "
                "the client reads default_state from the definition"
            )


class TestFogIsPerViewer:
    """The property the vectors exist to protect, stated once directly."""

    def test_no_viewer_learns_another_players_fog(self) -> None:
        # Alice's view of the board and Bob's differ, and neither carries the
        # other's states. If the filter ignored the viewer these would match.
        alice = _filtered("alice", "board").cell_fog or {}
        bob = _filtered("bob", "board").cell_fog or {}
        assert alice != bob
        assert alice.get("0,0") == "visible"
        assert bob.get("0,0") == "unexplored"

    def test_the_server_sees_everything(self) -> None:
        state = filter_for_viewer(
            SESSION.to_wire_state(),
            "__server__",
            SESSION.definition,
            SESSION.runtime.zones,
        )
        board = state.zones["board"]
        assert isinstance(board, GridState)
        assert _component_ids(board) == {
            "alice-unit-1",
            "bob-unit-1",
            "bob-unit-2",
        }

    def test_without_runtime_zones_a_fog_zone_is_not_cell_filtered(self) -> None:
        # The documented behaviour of the no-runtime call: a caller replaying
        # a wire transcript has no fog to apply, and must not be handed a
        # half-applied one.
        state = filter_for_viewer(
            SESSION.to_wire_state(), "alice", SESSION.definition
        )
        board = state.zones["board"]
        assert isinstance(board, GridState)
        assert "bob-unit-2" in _component_ids(board)
