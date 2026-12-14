"""Produce a player's view of game state.

This is the Python counterpart of ``engine/src/visibility.rs`` and must agree
with it exactly: the two engines serve the same wire state to the same
clients, so a disagreement here shows two players different games. Both are
driven from the shared vectors in ``tests/vectors/visibility.json``, which is
the contract between them rather than a description of either.

The filter reads only the zone's declaration and the viewer's name. It has no
access to game logic, which is why an audience fixed by hidden state -- the
spies in The Resistance, the pack in Werewolf -- cannot be resolved here and
is declared as a group instead. See :func:`private_role_admits`.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from typing import Union

from baize.definition import GameDefinition, PrivateVisibility, Visibility
from baize.runtime import GridZone, RuntimeZone
from baize.state import (
    CellPropertyValue,
    ComponentInstance,
    CounterState,
    GameState,
    GridState,
    SetState,
    SlotState,
    StackState,
    TrackState,
    ZoneState,
)

SERVER_VIEWER = "__server__"


def private_role_admits(role: str, owner: str | None, viewer: str) -> bool:
    """Decide whether ``viewer`` may read a zone private to ``role``.

    Three forms are resolved, and the model has no others:

    - ``"owner"``: the player whose instance of a per-player zone this is.
      The ordinary hand.
    - ``"others"``: every player except that one. The inverted hand --
      Hanabi, and Indian Poker, where the card is held facing out.
    - anything else: a seat, read as the name of the one player who may see
      it. Mastermind's codemaker knows the code they set, Scotland Yard's
      Mr X knows where Mr X is, Zendo's master holds the rule.

    A role that is none of these resolves to ``False``, so the zone is
    readable by nobody but the server. Those are the declared groups --
    ``{private: spies}``, ``{private: werewolves}``, ``{private: holder}`` --
    whose membership is fixed by the secret they protect or by state this
    function may not read. Hiding such a zone from everyone is the honest
    answer and not a useful one; delivering it is a transport's job.
    ``GameDefinition.validate`` rejects a role that is neither a seat nor a
    declared group, so an unrecognised role reaching this function means a
    runtime override introduced it, and the safe reading still applies.
    """
    if role == "owner":
        return owner is not None and owner == viewer
    if role == "others":
        return owner is not None and owner != viewer
    return role == viewer


def zone_component_count(zone: ZoneState) -> int:
    """How many components a zone holds, for the count a redaction keeps."""
    if isinstance(zone, GridState):
        return len(zone.cells)
    if isinstance(zone, (StackState, SetState)):
        return len(zone.components)
    if isinstance(zone, SlotState):
        return 1 if zone.component is not None else 0
    if isinstance(zone, CounterState):
        return 0
    if isinstance(zone, TrackState):
        return sum(len(v) for v in zone.positions.values())
    return 0


def redacted_zone(zone: ZoneState, count: int | None) -> ZoneState:
    """Same zone type, contents stripped, count preserved where it applies.

    A counter is the exception that matters: its value *is* its contents, so
    there is nothing to strip beside it and the value is dropped. Leaving the
    value in place published Power Grid's and Modern Art's money and Mafia de
    Cuba's stash to every opponent.

    ``count`` is ``None`` for a zone private to a group, whose audience this
    engine has declared it cannot resolve. Publishing a cardinality to
    everyone asserts something about what the audience's complement may know,
    and an engine that cannot say who the audience is has no basis for the
    assertion. It is also wrong in fact for two zones in the corpus: Mafia de
    Cuba's box, where the count is the running total of every take so far,
    and Werewolf's night_target, where an empty set and a chosen victim
    differ by one and that difference is whether the pack has acted.
    """
    if isinstance(zone, StackState):
        return StackState(components=[], count=count)
    if isinstance(zone, SetState):
        return SetState(components=[], count=count)
    if isinstance(zone, GridState):
        return GridState(cells={})
    if isinstance(zone, SlotState):
        return SlotState(component=None)
    if isinstance(zone, CounterState):
        return CounterState(value=None)
    if isinstance(zone, TrackState):
        return TrackState(positions={})
    return zone


def effective_visibility(
    zone_name: str,
    override_key: str,
    definition: GameDefinition,
    overrides: dict[str, Union[str, PrivateVisibility]] | None,
) -> Visibility | None:
    """Runtime override first, then the definition.

    A visibility transition writes an override rather than editing the
    definition, so the override has to win. For a per-player zone the key is
    ``"zone_name[player_name]"``.
    """
    if overrides:
        found = overrides.get(override_key)
        if found is not None:
            return found  # type: ignore[return-value]
    zone = definition.zones.get(zone_name)
    return zone.visibility if zone is not None else None


def _apply(
    zone: ZoneState,
    vis: Visibility | None,
    owner: str | None,
    viewer: str,
    groups: Collection[str] = (),
) -> ZoneState:
    """Redact one zone, or return it unchanged.

    ``groups`` names the definition's declared groups, which is how a private
    role that names an audience is told apart from one that names a seat. A
    group-private zone is redacted without its count; see
    :func:`redacted_zone`.
    """
    if vis is None or vis == "public":
        return zone
    if vis == "hidden":
        return redacted_zone(zone, zone_component_count(zone))
    if isinstance(vis, PrivateVisibility):
        if not private_role_admits(vis.private, owner, viewer):
            count = None if vis.private in groups else zone_component_count(zone)
            return redacted_zone(zone, count)
    return zone


def _parse_coord(coord: str) -> tuple[int, int] | None:
    """Parse a ``"col,row"`` wire coordinate, or ``None`` if it is not one."""
    parts = coord.split(",")
    if len(parts) != 2:
        return None
    try:
        return int(parts[0].strip()), int(parts[1].strip())
    except ValueError:
        return None


def apply_fog_filter(
    zone: ZoneState,
    runtime_zone: RuntimeZone,
    viewer: str,
) -> ZoneState:
    """Filter a fog-of-war grid cell by cell for ``viewer``.

    - visible cells keep everything
    - fogged cells lose their components, and keep their cell properties only
      where ``remember_terrain`` is set: what a scout saw of the ground stays
      remembered, what stood on it does not
    - unexplored cells lose both

    Every cell the viewer has fog state for is reported in ``cell_fog``,
    including cells that hold nothing, because "you have not been there" is
    itself something the client draws.

    A zone that is not a grid is returned unchanged: fog is declared on grids
    and nothing else can carry it.
    """
    if not isinstance(runtime_zone, GridZone) or runtime_zone.fog_config is None:
        return zone
    if not isinstance(zone, GridState):
        return zone

    remember_terrain = runtime_zone.fog_config.remember_terrain
    props = zone.cell_properties or {}

    # Every coordinate that either the wire state or the viewer's fog names.
    coords: dict[str, tuple[int, int]] = {}
    for coord in list(zone.cells.keys()) + list(props.keys()):
        parsed = _parse_coord(coord)
        if parsed is not None:
            coords.setdefault(coord, parsed)
    if runtime_zone.cell_fog is not None:
        for (col, row), player_fog in runtime_zone.cell_fog.items():
            if viewer in player_fog:
                coords.setdefault(f"{col},{row}", (col, row))

    cells: dict[str, ComponentInstance | list[ComponentInstance] | None] = {}
    filtered_props: dict[str, dict[str, CellPropertyValue]] = {}
    fog: dict[str, str] = {}

    for coord, (col, row) in coords.items():
        state = runtime_zone.cell_fog_state(col, row, viewer)
        fog[coord] = state
        if state == "visible":
            if coord in zone.cells:
                cells[coord] = zone.cells[coord]
            if coord in props:
                filtered_props[coord] = props[coord]
        elif state == "fogged":
            # Components are not included: they may have moved since.
            if remember_terrain and coord in props:
                filtered_props[coord] = props[coord]
        # "unexplored" keeps nothing.

    return GridState(
        cells=cells,
        cell_properties=filtered_props or None,
        cell_fog=fog or None,
    )


def filter_for_viewer(
    full_state: GameState,
    viewer: str,
    definition: GameDefinition,
    runtime_zones: dict[str, RuntimeZone] | None = None,
) -> GameState:
    """Return the state as ``viewer`` may see it.

    - public zones keep their components
    - hidden zones keep only their count
    - private zones are read by whoever the role admits, and everyone else
      keeps only the count; see :func:`private_role_admits`
    - a counter keeps its value only where the zone is readable
    - the server (``"__server__"``) sees everything

    Pass ``runtime_zones`` to filter a fog-of-war grid cell by cell as well;
    this is the parameter that ``filter_for_viewer_with_fog`` takes in
    ``engine/src/visibility.rs``. Without it a fog zone is filtered by zone
    alone, which is right for a caller that has no runtime -- a replay of a
    wire transcript -- and wrong for a server, which has one.
    """
    if viewer == SERVER_VIEWER:
        return full_state

    # Copy by round-tripping, so the caller's state is never mutated.
    filtered = GameState._from_dict(json.loads(full_state.to_json()))
    overrides = full_state.visibility_overrides

    for zone_name in list(filtered.zones.keys()):
        # A shared zone has no owner, so "owner" and "others" name nobody
        # and only a seat can read it.
        vis = effective_visibility(zone_name, zone_name, definition, overrides)
        filtered.zones[zone_name] = _apply(
            filtered.zones[zone_name], vis, None, viewer, definition.groups
        )
        # Fog applies on top of a readable zone, and only there: a zone the
        # viewer may not read at all is already redacted, and reporting its
        # fog would say which cells have been explored.
        if runtime_zones is not None and (vis is None or vis == "public"):
            runtime_zone = runtime_zones.get(zone_name)
            if runtime_zone is not None:
                filtered.zones[zone_name] = apply_fog_filter(
                    filtered.zones[zone_name], runtime_zone, viewer
                )

    for player_name, player_state in filtered.players.items():
        if player_state.zones is None:
            continue
        for zone_name in list(player_state.zones.keys()):
            vis = effective_visibility(
                zone_name, f"{zone_name}[{player_name}]", definition, overrides
            )
            player_state.zones[zone_name] = _apply(
                player_state.zones[zone_name], vis, player_name, viewer,
                definition.groups,
            )

    return filtered
