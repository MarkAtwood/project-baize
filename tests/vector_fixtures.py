"""Shared fixtures for the visibility vectors.

Both ``tests/test_visibility_python.py`` and
``tests/test_vectors_visibility.py`` build the same state from
``tests/vectors/visibility.json``, so the builder lives here rather than
being copied into each. The filter itself is not here: it is
``baize.visibility.filter_for_viewer``, the one the package ships.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "python"))

from baize.definition import GameDefinition  # noqa: E402
from baize.runtime import (  # noqa: E402
    ComponentData,
    ComponentId,
    GameSession,
    SetZone,
    StackZone,
)
from baize.state import (  # noqa: E402
    CounterState,
    GridState,
    SetState,
    SlotState,
    StackState,
    TrackState,
    ZoneState,
)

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
