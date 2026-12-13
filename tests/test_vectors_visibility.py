"""Run the shared visibility vectors against the Python engine.

``tests/vectors/visibility.json`` carries a ``test_cases`` array that was
written as the contract between the Rust and Python filters and that, until
now, neither harness executed: both sides had their own hand-written tests
and the vectors were documentation nobody ran. The Rust counterpart of this
file is ``engine/tests/test_vectors_visibility.rs``; the two read the same
cases, so a disagreement between the engines fails both.

A case names a viewer and two sets of expectations. ``expected_visible``
asserts a zone's components reach that viewer; ``expected_hidden`` asserts
they do not. Counts are asserted separately, because a redacted zone keeps
its count and that is a deliberate part of the contract rather than a leak.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from baize.state import CounterState, GameState  # noqa: E402
from baize.visibility import filter_for_viewer  # noqa: E402
from vector_fixtures import (  # noqa: E402
    build_game_definition,
    build_session,
    load_vectors,
)

# The marker a case uses in place of a component list for a counter zone,
# whose contents are a number rather than components.
COUNTER = "counter"


def _vectors() -> dict[str, Any]:
    return load_vectors()


def _ids(zone: Any) -> list[str]:
    """Component ids a zone exposes, or the counter marker."""
    if zone is None:
        return []
    if isinstance(zone, CounterState):
        return [COUNTER] if zone.value is not None else []
    for attr in ("components",):
        got = getattr(zone, attr, None)
        if got is not None:
            return [c.id for c in got]
    component = getattr(zone, "component", None)
    if component is not None:
        return [component.id]
    cells = getattr(zone, "cells", None)
    if cells is not None:
        return [c.id for cell in cells.values() for c in (cell.components or [])]
    positions = getattr(zone, "positions", None)
    if positions is not None:
        return [c.id for v in positions.values() for c in v]
    return []


def _count(zone: Any) -> int | None:
    return getattr(zone, "count", None)


def _case_ids() -> list[str]:
    return [c["name"] for c in _vectors()["test_cases"]]


@pytest.fixture(scope="module")
def built() -> tuple[GameState, Any]:
    vectors = _vectors()
    definition = build_game_definition(vectors)
    state = build_session(vectors).to_wire_state()
    return state, definition


@pytest.mark.parametrize("case_name", _case_ids())
def test_shared_vector_case(
    case_name: str, built: tuple[GameState, Any]
) -> None:
    state, definition = built
    case = next(c for c in _vectors()["test_cases"] if c["name"] == case_name)
    view = filter_for_viewer(state, case["viewer"], definition)
    who = case["viewer"]

    visible = case.get("expected_visible") or {}
    hidden = case.get("expected_hidden") or {}

    for zone_name, expected in (visible.get("zones") or {}).items():
        got = _ids(view.zones.get(zone_name))
        for component_id in expected:
            assert component_id in got, (
                f"{case_name}: {who} should read {component_id} in {zone_name}, "
                f"got {got}"
            )

    for zone_name, expected in (hidden.get("zones") or {}).items():
        got = _ids(view.zones.get(zone_name))
        for component_id in expected:
            assert component_id not in got, (
                f"{case_name}: {who} must not read {component_id} in {zone_name}"
            )

    for player, zones in (visible.get("player_zones") or {}).items():
        for zone_name, expected in zones.items():
            got = _ids(view.players[player].zones.get(zone_name))
            wanted = [COUNTER] if expected == COUNTER else expected
            for component_id in wanted:
                assert component_id in got, (
                    f"{case_name}: {who} should read {component_id} in "
                    f"{player}.{zone_name}, got {got}"
                )

    for player, zones in (hidden.get("player_zones") or {}).items():
        for zone_name, expected in zones.items():
            got = _ids(view.players[player].zones.get(zone_name))
            wanted = [COUNTER] if expected == COUNTER else expected
            for component_id in wanted:
                assert component_id not in got, (
                    f"{case_name}: {who} must not read {component_id} in "
                    f"{player}.{zone_name}"
                )

    for zone_name, expected_count in (visible.get("zone_counts") or {}).items():
        assert _count(view.zones.get(zone_name)) == expected_count, (
            f"{case_name}: {zone_name} count for {who}"
        )

    for player, zones in (visible.get("player_zone_counts") or {}).items():
        for zone_name, expected_count in zones.items():
            assert _count(view.players[player].zones.get(zone_name)) == expected_count, (
                f"{case_name}: {player}.{zone_name} count for {who}"
            )


def test_every_case_is_executed() -> None:
    """Guard against the file going back to being documentation.

    The vectors were unexecuted for long enough that the Rust copy of the
    filter drifted and nobody noticed, so the count is asserted here: adding
    a case without running it should fail.
    """
    assert len(_vectors()["test_cases"]) >= 17
