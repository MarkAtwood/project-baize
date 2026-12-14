"""Dataclasses matching game-definition.schema.json.

Mirrors the Rust structs in engine/src/definition.rs as closely as possible.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Collection
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Literal, Union

# ---------------------------------------------------------------------------
# JSON Schema validation (lazy-loaded)
# ---------------------------------------------------------------------------

_SCHEMA_CACHE: dict[str, Any] | None = None


def _load_schema() -> dict[str, Any]:
    """Load the game-definition JSON Schema, caching after first read."""
    global _SCHEMA_CACHE
    if _SCHEMA_CACHE is not None:
        return _SCHEMA_CACHE
    schema_path = Path(__file__).resolve().parent.parent.parent / "schema" / "game-definition.schema.json"
    if not schema_path.exists():
        return {}  # Schema file not found — skip validation gracefully
    _SCHEMA_CACHE = json.loads(schema_path.read_text(encoding="utf-8"))
    return _SCHEMA_CACHE


def _validate_against_schema(data: Any) -> None:
    """Validate a parsed dict against the game-definition JSON Schema.

    Raises ParseError with all validation errors if validation fails.
    Silently succeeds if the jsonschema package is not installed or
    the schema file is not found.
    """
    from baize.error import ParseError

    schema = _load_schema()
    if not schema:
        return

    try:
        import jsonschema  # type: ignore[import-untyped]
    except ImportError:
        return  # jsonschema not installed — skip validation

    validator_cls = jsonschema.validators.validator_for(schema)
    validator = validator_cls(schema)
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path))

    if errors:
        messages = []
        for err in errors[:10]:  # Cap at 10 errors to avoid flooding
            path = ".".join(str(p) for p in err.absolute_path) or "(root)"
            messages.append(f"  {path}: {err.message}")
        raise ParseError(
            f"Game definition failed schema validation ({len(errors)} error(s)):\n"
            + "\n".join(messages)
        )


# ---------------------------------------------------------------------------
# Visibility
# ---------------------------------------------------------------------------

VisibilityTier = Literal["public", "hidden"]


@dataclass
class VisibilityTransitionRule:
    """Declares a visibility change that fires on a phase transition."""

    zone: str
    new_visibility: str  # "public" or "hidden"
    player: str | None = None
    trigger: str | None = None
    phase: str | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> VisibilityTransitionRule:
        if "zone" not in d:
            raise ValueError("visibility_transition dict missing required 'zone' key")
        if "new_visibility" not in d:
            raise ValueError(
                "visibility_transition dict missing required 'new_visibility' key"
            )
        return VisibilityTransitionRule(
            zone=d["zone"],
            new_visibility=d["new_visibility"],
            player=d.get("player"),
            trigger=d.get("trigger"),
            phase=d.get("phase"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "zone": self.zone,
            "new_visibility": self.new_visibility,
        }
        if self.player is not None:
            out["player"] = self.player
        if self.trigger is not None:
            out["trigger"] = self.trigger
        if self.phase is not None:
            out["phase"] = self.phase
        return out


@dataclass
class PrivateVisibility:
    """Visible only to the named role (typically 'owner')."""

    private: str


Visibility = Union[VisibilityTier, PrivateVisibility]

GroupMembership = Literal["secret", "holder"]


@dataclass
class Group:
    """A named audience that is not a seat.

    A zone private to a group is served to nobody, which is the safe reading
    and not a useful one. The declaration exists for two reasons: so that a
    group name is distinguishable from a misspelling of ``owner``, which
    previously hid a zone from everyone with no error; and so that the state
    fixing the audience is named, for a transport that can deliver what this
    engine cannot.

    ``membership`` says why the audience is unresolvable, which is what tells
    a transport which construction it needs:

    - ``secret``: membership is fixed by hidden state and is itself a secret.
      Who the spies are is the thing the roster hides, so deciding whether a
      viewer may read it requires the answer it protects. No function over
      public structure can resolve this, in this language or any other.
    - ``holder``: membership follows whoever currently holds a component, so
      the audience changes hands. Computable from public state, unlike
      ``secret``, but not by a redaction function, which is deliberately
      given no access to game logic.
    """

    membership: GroupMembership
    determined_by: str
    note: str | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Group:
        membership = d["membership"]
        if membership not in ("secret", "holder"):
            raise ValueError(f"invalid group membership: {membership!r}")
        return Group(
            membership=membership,
            determined_by=d["determined_by"],
            note=d.get("note"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "membership": self.membership,
            "determined_by": self.determined_by,
        }
        if self.note is not None:
            out["note"] = self.note
        return out


Style = Literal["plain", "chess", "go", "cards", "hex", "mancala", "track", "tiles"]
Arrange = Literal["sites", "fan", "row", "column", "pile", "spread", "grid"]
Shape = Literal[
    "circle",
    "square",
    "rounded_rect",
    "hexagon",
    "meeple",
    "disc",
    "cube",
    "cylinder",
    "standee",
    "custom",
]
Gesture = Literal["tap", "drag", "drag_or_tap", "none"]
PhysicalForm = Literal[
    "poker_card",
    "bridge_card",
    "tarot_card",
    "mini_card",
    "square_tile",
    "hex_tile",
    "large_tile",
    "meeple",
    "disc_small",
    "disc_large",
    "cube_8mm",
    "cube_10mm",
    "pawn_cone",
    "standee_small",
    "standee_large",
    "d4_standard",
    "d6_standard",
    "d8_standard",
    "d10_standard",
    "d12_standard",
    "d20_standard",
    "d6_large",
    "token_round",
    "coin_metal",
]
Pick = Literal["component", "site", "zone", "player", "number", "option"]


@dataclass
class Appearance:
    """What one component looks like: the glyph primitive.

    Every piece in every game reduces to a shape bearing a mark. A Go stone
    is a circle with no glyph, a chess king a circle bearing U+2654, a
    Scrabble tile a square bearing a letter and a small value. A component
    with no appearance is drawn from its ``physical_form`` and
    ``component_type``, which is why an undecorated game still looks like a
    game rather than like labelled boxes.

    ``faces`` gives appearance per facing, each entry overriding the fields it
    names, which is how one card declaration carries both a face and the back
    it shares with every other card. Facing is display and rule state only and
    decides nothing about visibility: a face-down component in a public zone
    is visible to everyone, so a client must draw the back without relying on
    it to keep a secret. What is secret lives in a hidden or private zone, and
    :func:`baize.visibility.filter_for_viewer` already removed it.
    """

    shape: Shape | None = None
    fill: str | None = None
    stroke: str | None = None
    glyph: str | None = None
    glyph_color: str | None = None
    label: str | None = None
    scale: float | None = None
    asset: str | None = None
    faces: dict[str, Appearance] = field(default_factory=dict)
    note: str | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Appearance:
        return Appearance(
            shape=d.get("shape"),
            fill=d.get("fill"),
            stroke=d.get("stroke"),
            glyph=d.get("glyph"),
            glyph_color=d.get("glyph_color"),
            label=d.get("label"),
            scale=d.get("scale"),
            asset=d.get("asset"),
            faces={k: Appearance.from_dict(v) for k, v in (d.get("faces") or {}).items()},
            note=d.get("note"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key in (
            "shape",
            "fill",
            "stroke",
            "glyph",
            "glyph_color",
            "label",
            "scale",
            "asset",
            "note",
        ):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        if self.faces:
            out["faces"] = {k: v.to_dict() for k, v in self.faces.items()}
        return out


@dataclass
class ZoneLayout:
    """Where one zone sits on the table, and how its contents sit inside it.

    ``at`` is ``[x, y, width, height]`` in table units: an arbitrary grid the
    client scales to the viewport, fixing relative placement and proportion
    and never pixels. ``arrange`` of ``"sites"`` places components at the
    coordinates the zone's own geometry already defines -- its dimensions,
    nodes, points or lanes -- and is the right choice for any board; the other
    values are for containers with no geometry of their own.

    ``image`` and ``sites`` together are the escape hatch for a board whose
    geometry is a picture rather than a tiling, such as a map of London or of
    Europe. The engine never loads the image; it is a string passed through.
    """

    at: list[float] | None = None
    arrange: Arrange | None = None
    seat: str | None = None
    image: str | None = None
    sites: dict[str, list[float]] = field(default_factory=dict)
    z: int | None = None
    label: str | None = None
    note: str | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> ZoneLayout:
        return ZoneLayout(
            at=d.get("at"),
            arrange=d.get("arrange"),
            seat=d.get("seat"),
            image=d.get("image"),
            sites=dict(d.get("sites") or {}),
            z=d.get("z"),
            label=d.get("label"),
            note=d.get("note"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key in ("at", "arrange", "seat", "image", "z", "label", "note"):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        if self.sites:
            out["sites"] = self.sites
        return out


@dataclass
class InputStep:
    """One pick in a multi-step action: what the player chooses, and where from."""

    pick: Pick
    from_zone: str | None = None
    in_zone: str | None = None
    options: list[str] = field(default_factory=list)
    range: list[int] | None = None
    optional: bool | None = None
    prompt: str | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> InputStep:
        # "from" and "in" are Python keywords, so the fields carry a suffix
        # and the wire names are restored on the way out.
        return InputStep(
            pick=d["pick"],
            from_zone=d.get("from"),
            in_zone=d.get("in"),
            options=list(d.get("options") or []),
            range=d.get("range"),
            optional=d.get("optional"),
            prompt=d.get("prompt"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"pick": self.pick}
        if self.from_zone is not None:
            out["from"] = self.from_zone
        if self.in_zone is not None:
            out["in"] = self.in_zone
        if self.options:
            out["options"] = self.options
        for key in ("range", "optional", "prompt"):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        return out


@dataclass
class Interaction:
    """How moves are entered.

    Legality is not interaction: the engine says which moves are allowed, and
    this says what the player does with their hands to express one. An action
    no single gesture expresses gets a sequence of picks -- building a
    settlement and paying for it is one action and several picks -- which a
    client walks in order, holding its own state as it goes, and submits once.
    """

    gestures: dict[str, Gesture] = field(default_factory=dict)
    sequences: dict[str, list[InputStep]] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Interaction:
        return Interaction(
            gestures=dict(d.get("gestures") or {}),
            sequences={
                k: [InputStep.from_dict(s) for s in v]
                for k, v in (d.get("sequences") or {}).items()
            },
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.gestures:
            out["gestures"] = self.gestures
        if self.sequences:
            out["sequences"] = {
                k: [s.to_dict() for s in v] for k, v in self.sequences.items()
            }
        return out


@dataclass
class Presentation:
    """How to show the game.

    Every field is advice about appearance. None of it is rule state, and none
    of it may decide what a player is allowed to see: that is the zone's
    visibility, enforced by :func:`baize.visibility.filter_for_viewer` before a
    client is handed anything. A client renders from the state it was served,
    which for a hidden zone is a count and nothing else, so a presentation
    block cannot leak what the filter removed -- there is nothing left in hand
    to leak. A renderer that needs state the viewer was not served is asking
    the wrong question.

    The whole block is optional, and so is every field in it. A definition
    without one still plays, and a client that ignores one still renders
    correctly, if less prettily. That is deliberate: presentation must never
    become a second place where a game is partly defined.
    """

    style: Style | None = None
    table: dict[str, ZoneLayout] = field(default_factory=dict)
    appearance: dict[str, Appearance] = field(default_factory=dict)
    interaction: Interaction | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Presentation:
        interaction = d.get("interaction")
        return Presentation(
            style=d.get("style"),
            table={k: ZoneLayout.from_dict(v) for k, v in (d.get("table") or {}).items()},
            appearance={
                k: Appearance.from_dict(v) for k, v in (d.get("appearance") or {}).items()
            },
            interaction=Interaction.from_dict(interaction) if interaction else None,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.style is not None:
            out["style"] = self.style
        if self.table:
            out["table"] = {k: v.to_dict() for k, v in self.table.items()}
        if self.appearance:
            out["appearance"] = {k: v.to_dict() for k, v in self.appearance.items()}
        if self.interaction is not None:
            interaction = self.interaction.to_dict()
            if interaction:
                out["interaction"] = interaction
        return out


def _visibility_from_raw(raw: object) -> Visibility:
    if isinstance(raw, str):
        if raw not in ("public", "hidden"):
            raise ValueError(f"invalid visibility tier: {raw!r}")
        return raw  # type: ignore[return-value]
    if isinstance(raw, dict):
        if "private" not in raw:
            raise ValueError(
                f"visibility dict must contain 'private' key, got {raw!r}"
            )
        return PrivateVisibility(private=raw["private"])
    raise ValueError(f"invalid visibility value: {raw!r}")


def _visibility_to_raw(v: Visibility) -> object:
    if isinstance(v, str):
        return v
    return {"private": v.private}


# ---------------------------------------------------------------------------
# Enums as Literals
# ---------------------------------------------------------------------------

ZoneTypeName = Literal[
    "grid", "hex_grid", "graph", "ordered_stack",
    "set", "queue", "single_slot", "track", "counter",
]

FogStateLiteral = Literal["unexplored", "visible", "fogged"]

_VALID_FOG_STATES: frozenset[str] = frozenset({"unexplored", "visible", "fogged"})


@dataclass
class FogOfWarConfig:
    """Per-cell per-player fog-of-war configuration for grid zones."""

    vision_range: int = 0
    default_state: FogStateLiteral = "unexplored"
    remember_terrain: bool = True

    def __post_init__(self) -> None:
        if self.vision_range < 0:
            raise ValueError(
                f"vision_range must be >= 0, got {self.vision_range}"
            )
        if self.default_state not in _VALID_FOG_STATES:
            raise ValueError(
                f"default_state must be one of {_VALID_FOG_STATES}, "
                f"got {self.default_state!r}"
            )

    @staticmethod
    def from_dict(d: dict[str, Any]) -> FogOfWarConfig:
        return FogOfWarConfig(
            vision_range=d.get("vision_range", 0),
            default_state=d.get("default_state", "unexplored"),
            remember_terrain=d.get("remember_terrain", True),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.vision_range != 0:
            out["vision_range"] = self.vision_range
        if self.default_state != "unexplored":
            out["default_state"] = self.default_state
        if not self.remember_terrain:
            out["remember_terrain"] = self.remember_terrain
        return out

PrimitiveTypeName = Literal[
    "step", "slide", "hop", "leap", "place", "draw",
    "move_to", "swap", "remove", "promote", "flip", "castle",
]

DirectionNameLiteral = Literal[
    "orthogonal", "diagonal", "adjacent", "forward",
    "forward_diagonal", "backward", "backward_diagonal",
]

Direction = Union[DirectionNameLiteral, list[DirectionNameLiteral], str]

CastleSideLiteral = Literal["kingside", "queenside"]

AdjacencyLiteral = Literal["orthogonal_4", "orthogonal_8", "hex_6"]

InformationTypeLiteral = Literal["perfect", "imperfect"]

TurnOrderTypeLiteral = Literal["alternating", "round_robin", "simultaneous", "reactive"]

EndResultLiteral = Literal["win", "loss", "draw"]

# Capacity: either an int or the string "unlimited"
Capacity = Union[int, Literal["unlimited"]]

# Dimensions: either [width, height] or a single int
Dimensions = Union[list[int], int]

# ComponentCount: either an int or "unlimited"
ComponentCount = Union[int, Literal["unlimited"]]


# ---------------------------------------------------------------------------
# GridLabels
# ---------------------------------------------------------------------------

@dataclass
class GridLabels:
    files: list[str] | None = None
    ranks: list[str | int] | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> GridLabels:
        return GridLabels(
            files=d.get("files"),
            ranks=d.get("ranks"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.files is not None:
            out["files"] = self.files
        if self.ranks is not None:
            out["ranks"] = self.ranks
        return out


# ---------------------------------------------------------------------------
# Promotion
# ---------------------------------------------------------------------------

@dataclass
class Promotion:
    trigger: str
    choices: list[str]

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Promotion:
        if "trigger" not in d:
            raise ValueError("promotion dict missing required 'trigger' key")
        if "choices" not in d:
            raise ValueError("promotion dict missing required 'choices' key")
        return Promotion(trigger=d["trigger"], choices=d["choices"])

    def to_dict(self) -> dict[str, Any]:
        return {"trigger": self.trigger, "choices": self.choices}


# ---------------------------------------------------------------------------
# MovementPrimitive
# ---------------------------------------------------------------------------

@dataclass
class MovementPrimitive:
    primitive: PrimitiveTypeName
    direction: Direction | None = None
    distance: int | None = None
    dx: int | None = None
    dy: int | None = None
    target_zone: str | None = None
    condition: str | None = None
    repeat: Any | None = None
    after: list[str] = field(default_factory=list)
    side: CastleSideLiteral | None = None
    over: int | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> MovementPrimitive:
        if "primitive" not in d:
            raise ValueError("movement dict missing required 'primitive' key")
        return MovementPrimitive(
            primitive=d["primitive"],
            direction=d.get("direction"),
            distance=d.get("distance"),
            dx=d.get("dx"),
            dy=d.get("dy"),
            target_zone=d.get("target_zone"),
            condition=d.get("condition"),
            repeat=d.get("repeat"),
            after=d.get("after", []),
            side=d.get("side"),
            over=d.get("over"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"primitive": self.primitive}
        if self.direction is not None:
            out["direction"] = self.direction
        if self.distance is not None:
            out["distance"] = self.distance
        if self.dx is not None:
            out["dx"] = self.dx
        if self.dy is not None:
            out["dy"] = self.dy
        if self.target_zone is not None:
            out["target_zone"] = self.target_zone
        if self.condition is not None:
            out["condition"] = self.condition
        if self.repeat is not None:
            out["repeat"] = self.repeat
        if self.after:
            out["after"] = self.after
        if self.side is not None:
            out["side"] = self.side
        if self.over is not None:
            out["over"] = self.over
        return out


# ---------------------------------------------------------------------------
# Zone
# ---------------------------------------------------------------------------


def _extra_keys(cls: type, d: dict[str, Any]) -> dict[str, Any]:
    """Keys the schema permits on `cls` but the dataclass does not model.

    The schema leaves additionalProperties open on zone, component, phase,
    rule and end_condition. Games have used that permission and both
    engines used to discard whatever they found: Ogre's component stats,
    Snakes and Ladders' actual snakes and ladders, and `note` on most
    rules were parsed and thrown away. Capturing them keeps a definition
    that goes through an engine the same definition that came in.
    """
    known = {f.name for f in fields(cls)} - {"extra"}
    return {k: v for k, v in d.items() if k not in known}


@dataclass
class Zone:
    zone_type: ZoneTypeName
    visibility: Visibility
    per_player: bool | None = None
    capacity: Capacity | None = None
    dimensions: Dimensions | None = None
    intersections: bool | None = None
    labels: GridLabels | None = None
    coloring: str | None = None
    adjacency: AdjacencyLiteral | None = None
    valid_cells: list[list[int]] | None = None
    star_points: list[list[int]] | None = None
    draw_visibility: Visibility | None = None
    dynamic: bool | None = None
    length: int | None = None
    lanes: str | None = None
    points: int | None = None
    connectivity: int | None = None
    edge_ownership: Any | None = None
    cell_type: str | None = None
    direction: str | None = None
    nodes: list[str] | None = None
    edges: list[list[str]] | None = None
    node_properties: dict[str, dict[str, str | int | bool]] | None = None
    note: str | None = None
    cell_properties: dict[str, dict[str, str | int | bool]] | None = None
    storage: str | None = None  # "dense" or "sparse"
    stacking_limit: int | None = None
    fog_of_war: FogOfWarConfig | None = None

    # Keys the schema permits but this dataclass does not model: see
    # _extra_keys.
    extra: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Zone:
        if "zone_type" not in d:
            raise ValueError("zone dict missing required 'zone_type' key")
        if "visibility" not in d:
            raise ValueError("zone dict missing required 'visibility' key")
        labels_raw = d.get("labels")
        labels = GridLabels.from_dict(labels_raw) if labels_raw is not None else None
        draw_vis_raw = d.get("draw_visibility")
        draw_vis = _visibility_from_raw(draw_vis_raw) if draw_vis_raw is not None else None
        stacking_raw = d.get("stacking_limit")
        stacking_limit: int | None = None
        if stacking_raw is not None:
            if not isinstance(stacking_raw, int) or isinstance(stacking_raw, bool):
                raise ValueError(
                    f"stacking_limit must be a non-negative integer, got {stacking_raw!r}"
                )
            if stacking_raw < 0:
                raise ValueError(
                    f"stacking_limit must be a non-negative integer, got {stacking_raw}"
                )
            stacking_limit = stacking_raw
        fog_raw = d.get("fog_of_war")
        fog_of_war = FogOfWarConfig.from_dict(fog_raw) if fog_raw is not None else None
        return Zone(
            zone_type=d["zone_type"],
            visibility=_visibility_from_raw(d["visibility"]),
            per_player=d.get("per_player"),
            capacity=d.get("capacity"),
            dimensions=d.get("dimensions"),
            intersections=d.get("intersections"),
            labels=labels,
            coloring=d.get("coloring"),
            adjacency=d.get("adjacency"),
            valid_cells=d.get("valid_cells"),
            star_points=d.get("star_points"),
            draw_visibility=draw_vis,
            dynamic=d.get("dynamic"),
            length=d.get("length"),
            lanes=d.get("lanes"),
            points=d.get("points"),
            connectivity=d.get("connectivity"),
            edge_ownership=d.get("edge_ownership"),
            cell_type=d.get("cell_type"),
            direction=d.get("direction"),
            nodes=d.get("nodes"),
            edges=d.get("edges"),
            node_properties=d.get("node_properties"),
            note=d.get("note"),
            cell_properties=d.get("cell_properties"),
            storage=d.get("storage"),
            stacking_limit=stacking_limit,
            fog_of_war=fog_of_war,
            extra=_extra_keys(Zone, d),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "zone_type": self.zone_type,
            "visibility": _visibility_to_raw(self.visibility),
        }
        if self.per_player is not None:
            out["per_player"] = self.per_player
        if self.capacity is not None:
            out["capacity"] = self.capacity
        if self.dimensions is not None:
            out["dimensions"] = self.dimensions
        if self.intersections is not None:
            out["intersections"] = self.intersections
        if self.labels is not None:
            out["labels"] = self.labels.to_dict()
        if self.coloring is not None:
            out["coloring"] = self.coloring
        if self.adjacency is not None:
            out["adjacency"] = self.adjacency
        if self.valid_cells is not None:
            out["valid_cells"] = self.valid_cells
        if self.star_points is not None:
            out["star_points"] = self.star_points
        if self.draw_visibility is not None:
            out["draw_visibility"] = _visibility_to_raw(self.draw_visibility)
        if self.dynamic is not None:
            out["dynamic"] = self.dynamic
        if self.length is not None:
            out["length"] = self.length
        if self.lanes is not None:
            out["lanes"] = self.lanes
        if self.points is not None:
            out["points"] = self.points
        if self.connectivity is not None:
            out["connectivity"] = self.connectivity
        if self.edge_ownership is not None:
            out["edge_ownership"] = self.edge_ownership
        if self.cell_type is not None:
            out["cell_type"] = self.cell_type
        if self.direction is not None:
            out["direction"] = self.direction
        if self.nodes is not None:
            out["nodes"] = self.nodes
        if self.edges is not None:
            out["edges"] = self.edges
        if self.node_properties is not None:
            out["node_properties"] = self.node_properties
        if self.note is not None:
            out["note"] = self.note
        if self.cell_properties is not None:
            out["cell_properties"] = self.cell_properties
        if self.storage is not None:
            out["storage"] = self.storage
        if self.stacking_limit is not None:
            out["stacking_limit"] = self.stacking_limit
        if self.fog_of_war is not None:
            out["fog_of_war"] = self.fog_of_war.to_dict()
        out.update(self.extra)
        return out


# ---------------------------------------------------------------------------
# Owner  (Rust: enum Owner { PerPlayer, Named(String) })
# ---------------------------------------------------------------------------

Owner = str  # "per_player", "neutral", "shared", or a player name


# ---------------------------------------------------------------------------
# Component
# ---------------------------------------------------------------------------

@dataclass
class Component:
    registry: str | None = None
    extends: str | None = None
    owner: Owner | None = None
    count: ComponentCount | None = None
    movement: list[MovementPrimitive] = field(default_factory=list)
    properties: dict[str, Any] | None = None
    facing: str | None = None
    physical_form: PhysicalForm | None = None
    appearance: Appearance | None = None
    promotion: Promotion | None = None
    constraints: list[str] = field(default_factory=list)
    special: str | None = None
    types: dict[str, Any] | None = None
    one_of_each: bool | None = None
    span: int | None = None
    supply: Any | None = None
    adds: Any | None = None
    note: str | None = None

    # Keys the schema permits but this dataclass does not model: see
    # _extra_keys.
    extra: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Component:
        movement_raw = d.get("movement", [])
        movement = [MovementPrimitive.from_dict(m) for m in movement_raw]
        promo_raw = d.get("promotion")
        promotion = Promotion.from_dict(promo_raw) if promo_raw is not None else None
        return Component(
            registry=d.get("registry"),
            extends=d.get("extends"),
            owner=d.get("owner"),
            count=d.get("count"),
            movement=movement,
            properties=d.get("properties"),
            facing=d.get("facing"),
            physical_form=d.get("physical_form"),
            appearance=(
                Appearance.from_dict(d["appearance"]) if d.get("appearance") else None
            ),
            promotion=promotion,
            constraints=d.get("constraints", []),
            special=d.get("special"),
            types=d.get("types"),
            one_of_each=d.get("one_of_each"),
            span=d.get("span"),
            supply=d.get("supply"),
            adds=d.get("adds"),
            note=d.get("note"),
            extra=_extra_keys(Component, d),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.registry is not None:
            out["registry"] = self.registry
        if self.extends is not None:
            out["extends"] = self.extends
        if self.owner is not None:
            out["owner"] = self.owner
        if self.count is not None:
            out["count"] = self.count
        if self.movement:
            out["movement"] = [m.to_dict() for m in self.movement]
        if self.properties is not None:
            out["properties"] = self.properties
        if self.facing is not None:
            out["facing"] = self.facing
        if self.physical_form is not None:
            out["physical_form"] = self.physical_form
        if self.appearance is not None:
            appearance = self.appearance.to_dict()
            if appearance:
                out["appearance"] = appearance
        if self.promotion is not None:
            out["promotion"] = self.promotion.to_dict()
        if self.constraints:
            out["constraints"] = self.constraints
        if self.special is not None:
            out["special"] = self.special
        if self.types is not None:
            out["types"] = self.types
        if self.one_of_each is not None:
            out["one_of_each"] = self.one_of_each
        if self.span is not None:
            out["span"] = self.span
        if self.supply is not None:
            out["supply"] = self.supply
        if self.adds is not None:
            out["adds"] = self.adds
        if self.note is not None:
            out["note"] = self.note
        out.update(self.extra)
        return out


# ---------------------------------------------------------------------------
# TurnOrder
# ---------------------------------------------------------------------------

# ActionsPerTurn: either an int or a list of structured action slots
ActionsPerTurn = Union[int, list[dict[str, Any]]]


@dataclass
class TurnOrder:
    type: TurnOrderTypeLiteral
    players: list[str] | None = None
    actions_per_turn: ActionsPerTurn | None = None
    mandatory: bool | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> TurnOrder:
        if "type" not in d:
            raise ValueError("turn_order dict missing required 'type' key")
        return TurnOrder(
            type=d["type"],
            players=d.get("players"),
            actions_per_turn=d.get("actions_per_turn"),
            mandatory=d.get("mandatory"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"type": self.type}
        if self.players is not None:
            out["players"] = self.players
        if self.actions_per_turn is not None:
            out["actions_per_turn"] = self.actions_per_turn
        if self.mandatory is not None:
            out["mandatory"] = self.mandatory
        return out


# ---------------------------------------------------------------------------
# ServerAction  (Rust: enum { Single(String), Multiple(Vec<String>) })
# ---------------------------------------------------------------------------

ServerAction = Union[str, list[str]]


# ---------------------------------------------------------------------------
# Phase
# ---------------------------------------------------------------------------

@dataclass
class Phase:
    name: str
    type: str | None = None
    simultaneous: bool | None = None
    server_action: ServerAction | None = None
    action: str | None = None
    actions_per_turn: int | None = None
    starts_with: str | None = None
    trigger: str | None = None
    choices: list[str] = field(default_factory=list)
    ends_when: str | None = None
    then: str | None = None
    resolve: str | None = None
    # Why this phase exists, in prose. Root leans on these: fifteen phases
    # across four asymmetric factions, where the note is often the only
    # thing distinguishing one faction's turn from another's.
    note: str | None = None

    # Keys the schema permits but this dataclass does not model: see
    # _extra_keys.
    extra: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Phase:
        return Phase(
            name=d["name"],
            type=d.get("type"),
            simultaneous=d.get("simultaneous"),
            server_action=d.get("server_action"),
            action=d.get("action"),
            actions_per_turn=d.get("actions_per_turn"),
            starts_with=d.get("starts_with"),
            trigger=d.get("trigger"),
            choices=d.get("choices", []),
            ends_when=d.get("ends_when"),
            then=d.get("then"),
            resolve=d.get("resolve"),
            note=d.get("note"),
            extra=_extra_keys(Phase, d),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name}
        if self.type is not None:
            out["type"] = self.type
        if self.simultaneous is not None:
            out["simultaneous"] = self.simultaneous
        if self.server_action is not None:
            out["server_action"] = self.server_action
        if self.action is not None:
            out["action"] = self.action
        if self.actions_per_turn is not None:
            out["actions_per_turn"] = self.actions_per_turn
        if self.starts_with is not None:
            out["starts_with"] = self.starts_with
        if self.trigger is not None:
            out["trigger"] = self.trigger
        if self.choices:
            out["choices"] = self.choices
        if self.ends_when is not None:
            out["ends_when"] = self.ends_when
        if self.then is not None:
            out["then"] = self.then
        if self.resolve is not None:
            out["resolve"] = self.resolve
        if self.note is not None:
            out["note"] = self.note
        out.update(self.extra)
        return out


# ---------------------------------------------------------------------------
# Rule
# ---------------------------------------------------------------------------

@dataclass
class Rule:
    definition: str | None = None
    action: str | None = None
    constraint: str | None = None
    constraints: list[str] = field(default_factory=list)
    trigger: str | None = None
    window: str | None = None
    effect: str | None = None
    requires: list[str] = field(default_factory=list)
    server_resolves: str | None = None
    # Why this rule exists, or what the rulebook says, in prose. Used by
    # many games and dropped by both engines until now.
    note: str | None = None

    # Keys the schema permits but this dataclass does not model: see
    # _extra_keys.
    extra: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Rule:
        return Rule(
            definition=d.get("definition"),
            action=d.get("action"),
            constraint=d.get("constraint"),
            constraints=d.get("constraints", []),
            trigger=d.get("trigger"),
            window=d.get("window"),
            effect=d.get("effect"),
            requires=d.get("requires", []),
            server_resolves=d.get("server_resolves"),
            note=d.get("note"),
            extra=_extra_keys(Rule, d),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.definition is not None:
            out["definition"] = self.definition
        if self.action is not None:
            out["action"] = self.action
        if self.constraint is not None:
            out["constraint"] = self.constraint
        if self.constraints:
            out["constraints"] = self.constraints
        if self.trigger is not None:
            out["trigger"] = self.trigger
        if self.window is not None:
            out["window"] = self.window
        if self.effect is not None:
            out["effect"] = self.effect
        if self.requires:
            out["requires"] = self.requires
        if self.server_resolves is not None:
            out["server_resolves"] = self.server_resolves
        if self.note is not None:
            out["note"] = self.note
        out.update(self.extra)
        return out


# ---------------------------------------------------------------------------
# EndCondition
# ---------------------------------------------------------------------------

@dataclass
class EndCondition:
    result: EndResultLiteral
    condition: str
    player: str | None = None
    name: str | None = None
    # Why this condition exists, in prose. Dropped by both engines until
    # now, like Phase.note; no game uses it yet.
    note: str | None = None

    # Keys the schema permits but this dataclass does not model: see
    # _extra_keys.
    extra: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> EndCondition:
        if "result" not in d:
            raise ValueError("end_condition dict missing required 'result' key")
        if "condition" not in d:
            raise ValueError("end_condition dict missing required 'condition' key")
        return EndCondition(
            result=d["result"],
            condition=d["condition"],
            player=d.get("player"),
            name=d.get("name"),
            note=d.get("note"),
            extra=_extra_keys(EndCondition, d),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "result": self.result,
            "condition": self.condition,
        }
        if self.player is not None:
            out["player"] = self.player
        if self.name is not None:
            out["name"] = self.name
        if self.note is not None:
            out["note"] = self.note
        out.update(self.extra)
        return out


# ---------------------------------------------------------------------------
# Authority
# ---------------------------------------------------------------------------

#: The classes of trust a ``server_only`` entry may need, and all of them.
#:
#: Closed on purpose. The point of a class is to be arguable: a reviewer
#: should be able to say "that is not hidden state, it is a query over it" and
#: be making a checkable claim, which an open vocabulary cannot support.
#: Counts across the catalogue, and the reasoning for each, are in the issue
#: tracker under baize-zi2m.
TRUST_CLASSES: tuple[str, ...] = (
    "hidden_state",
    "hidden_state_query",
    "public_randomness",
    "secret_aggregate",
    "race",
    "standing_value",
    "secret_audience",
)


@dataclass
class Authority:
    server_only: list[str]
    client_verifiable: list[str]
    wasm_required: list[str] = field(default_factory=list)
    # Argument names that refer to nothing declared: which row, which
    # direction, how many players. Declaring them is what gives
    # check_references its teeth, because without the list a parameter and a
    # typo look alike and every unresolved argument has to be tolerated.
    parameters: list[str] = field(default_factory=list)
    # What class of trust each server_only entry needs, keyed by class name,
    # which must be one of TRUST_CLASSES. A class says what trust is needed,
    # never who provides it: hidden_state is not "mental poker" and
    # public_randomness is not "commit-reveal". Mapping a class onto a
    # protocol is a transport's job. Empty is tolerated here so a definition
    # built in memory need not fill it, but check_classes requires every
    # server_only entry to be classified.
    classes: dict[str, list[str]] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Authority:
        if "server_only" not in d:
            raise ValueError("authority dict missing required 'server_only' key")
        if "client_verifiable" not in d:
            raise ValueError("authority dict missing required 'client_verifiable' key")
        return Authority(
            server_only=d["server_only"],
            client_verifiable=d["client_verifiable"],
            wasm_required=d.get("wasm_required", []),
            parameters=d.get("parameters", []),
            classes=d.get("classes", {}),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "server_only": self.server_only,
            "client_verifiable": self.client_verifiable,
        }
        if self.wasm_required:
            out["wasm_required"] = self.wasm_required
        if self.parameters:
            out["parameters"] = self.parameters
        if self.classes:
            out["classes"] = self.classes
        return out

    def entries(self) -> list[str]:
        """Every entry across all three lists."""
        return [*self.server_only, *self.client_verifiable, *self.wasm_required]

    @staticmethod
    def parse_entry(entry: str) -> tuple[str, list[str]]:
        """Split one entry into its verb and its argument atoms.

        An entry is either an operation -- a verb and parenthesised arguments,
        as ``deal(draw_deck, hand, 2)`` -- or a bare capability naming an
        aspect of the game whose verifiability is claimed, as
        ``battle_resolution``. A capability yields no atoms.

        Three argument idioms flatten to the atoms they contain: a named
        argument ``count:1`` yields its value, a flow ``bar -> board`` yields
        both ends, and a path ``board/cell`` is left whole for the caller to
        resolve by its head.
        """
        e = entry.strip()
        if "(" not in e:
            return e, []
        verb, rest = e[: e.index("(")], e[e.index("(") + 1 : e.rindex(")")]
        atoms: list[str] = []
        for arg in (x.strip() for x in rest.split(",")):
            if not arg:
                continue
            # A named argument contributes its value, not its label: the label
            # is part of the verb's shape rather than a reference.
            if ":" in arg and not arg.startswith("wasm:"):
                arg = arg.split(":", 1)[1].strip()
            atoms.extend(p for p in (x.strip() for x in arg.split("->")) if p)
        return verb.strip(), atoms

    @staticmethod
    def _is_literal(atom: str) -> bool:
        """Whether an atom is a literal rather than a reference: 2, or 2d6."""
        return atom.isdigit() or re.fullmatch(r"[0-9]+d[0-9]+", atom) is not None

    def check_references(self, known: Collection[str]) -> None:
        """Check that every argument names something.

        ``known`` holds the declared zones, components and players. An
        argument passes if it is a literal, if it resolves against ``known``
        by its head -- so ``board/cell`` needs only ``board`` -- or if it is
        declared in :attr:`parameters`. Anything else refers to nothing, which
        is what this exists to catch: ``games/root.json`` once listed
        ``roll(battle_dice)`` with no such component anywhere, and the test
        covering it asserted only that some entry contained "roll".

        Raises:
            ValidationError: if any argument names nothing.
        """
        from baize.error import ValidationError

        for entry in self.entries():
            verb, atoms = self.parse_entry(entry)
            if not verb:
                raise ValidationError(f"authority entry {entry!r} has no verb")
            for atom in atoms:
                if self._is_literal(atom):
                    continue
                head = atom.split("/")[0]
                if head in known or head in self.parameters:
                    continue
                raise ValidationError(
                    f"authority entry {entry!r} names {head!r}, which is not a "
                    "declared zone, component or player, and is not listed in "
                    "authority.parameters"
                )

    def check_classes(self) -> None:
        """Check that every ``server_only`` entry is classified, and only those.

        Four things, in the order a mistake is most likely to be made: every
        class name is one of :data:`TRUST_CLASSES`; every entry under a class
        is a ``server_only`` entry, since an operation that needs no trust has
        no class of it; no entry is under two classes; and every
        ``server_only`` entry is under one. The last is what the classes exist
        for, making an unclassified operation an error rather than a comment.

        Note what is *not* checked: that no zone belongs to two runs. A run is
        derived by :meth:`runs`, which partitions, so a zone is in exactly one
        run by construction and the check could not fail. The issue that
        specified it asked for it as a guard against a declared membership
        disagreeing with the entries; deriving the membership instead of
        declaring it removed the possibility.
        """
        from baize.error import ValidationError

        owner: dict[str, str] = {}
        for cls, entries in self.classes.items():
            if cls not in TRUST_CLASSES:
                raise ValidationError(
                    f"authority.classes names class {cls!r}, which is not one of "
                    f"{TRUST_CLASSES}"
                )
            for entry in entries:
                if entry not in self.server_only:
                    raise ValidationError(
                        f"authority.classes puts {entry!r} under {cls!r}, but it is "
                        "not in authority.server_only; only an operation that needs "
                        "trust has a class of it"
                    )
                if entry in owner:
                    raise ValidationError(
                        f"authority entry {entry!r} is under two classes, "
                        f"{owner[entry]!r} and {cls!r}; one operation needs one "
                        "class of trust"
                    )
                owner[entry] = cls
        for entry in self.server_only:
            if entry not in owner:
                raise ValidationError(
                    f"authority.server_only holds {entry!r} with no class in "
                    f"authority.classes; say which of {TRUST_CLASSES} it needs, or "
                    "take it out of server_only if it needs no trust at all"
                )

    def runs(self, known: Collection[str]) -> list[list[str]]:
        """The runs of hidden state this game opens.

        A run is *not* a zone. It is the transitive closure of the names that
        ``hidden_state`` operations move positions between, because a
        transport must open one run over all of them or none: mahjong's
        ``wall`` and ``dead_wall`` look like two decks and are one, since
        ``reserve(wall, dead_wall, count:14)`` takes positions from the first
        into the second, and anything opening them separately could not carry
        that operation. Grouping by an operation's first argument gets that
        case wrong, and ``skip-bo``'s ``draw_pile`` and ``stockpile`` with it.

        Nothing declares this, which is the point: the membership follows from
        entries that are already reference-checked, so there is no second
        place for it to disagree with itself. Across the catalogue it comes out
        as 39 games with no run, 35 with one, 3 with two and 2 with three, the
        largest being ``fury-of-dracula`` -- two decks and a hidden position
        that never exchange a position with each other -- and ``root``.

        ``known`` holds the declared zones, components and players, so that a
        parameter such as ``count`` is not mistaken for a zone. Returns the
        runs in no particular order, each sorted.
        """
        # Union-find, flat. ponytail: find walks the parent chain with no rank
        # or path compression, which is nothing when a run spans a handful of
        # zones; if a game ever declares hundreds of linked zones, compress.
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            while parent.get(x, x) != x:
                x = parent[x]
            return x

        for entry in self.classes.get("hidden_state", []):
            _, atoms = Authority.parse_entry(entry)
            refs = [a for a in (x.split("/")[0] for x in atoms) if a in known]
            for r in refs:
                parent.setdefault(r, r)
            for a, b in zip(refs, refs[1:]):
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[ra] = rb

        grouped: dict[str, list[str]] = {}
        for name in parent:
            grouped.setdefault(find(name), []).append(name)
        return [sorted(v) for v in grouped.values()]


# ---------------------------------------------------------------------------
# BettingRound
# ---------------------------------------------------------------------------

@dataclass
class ClaimWindowDef:
    """Configuration for a claim window opened by a trigger."""

    eligible: str  # "all_except_current" or "next_in_order"
    actions: list[str]  # Valid claim action names
    priority: list[str]  # Priority order, highest first
    default: str  # Default action for non-respondents
    timeout: int | None = None  # Seconds before auto-submit

    @staticmethod
    def from_dict(d: dict[str, Any]) -> ClaimWindowDef:
        if "eligible" not in d:
            raise ValueError("claim_window dict missing required 'eligible' key")
        if "actions" not in d:
            raise ValueError("claim_window dict missing required 'actions' key")
        if "priority" not in d:
            raise ValueError("claim_window dict missing required 'priority' key")
        if "default" not in d:
            raise ValueError("claim_window dict missing required 'default' key")
        return ClaimWindowDef(
            eligible=d["eligible"],
            actions=d["actions"],
            priority=d["priority"],
            default=d["default"],
            timeout=d.get("timeout"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "eligible": self.eligible,
            "actions": self.actions,
            "priority": self.priority,
            "default": self.default,
        }
        if self.timeout is not None:
            out["timeout"] = self.timeout
        return out


@dataclass
class TriggerDef:
    """A trigger that fires after a specific action type, opening a claim window."""

    on_action: str  # Action type that activates this trigger
    claim_window: ClaimWindowDef
    condition: str | None = None  # Optional CEL condition

    @staticmethod
    def from_dict(d: dict[str, Any]) -> TriggerDef:
        if "on_action" not in d:
            raise ValueError("trigger dict missing required 'on_action' key")
        if "claim_window" not in d:
            raise ValueError("trigger dict missing required 'claim_window' key")
        return TriggerDef(
            on_action=d["on_action"],
            claim_window=ClaimWindowDef.from_dict(d["claim_window"]),
            condition=d.get("condition"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "on_action": self.on_action,
            "claim_window": self.claim_window.to_dict(),
        }
        if self.condition is not None:
            out["condition"] = self.condition
        return out


@dataclass
class ResourceDef:
    """An external data resource referenced by game logic."""

    resource_type: str  # "word_list", "lookup_table"
    name: str  # identifier (e.g. "twl06", "sowpods")
    note: str | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> ResourceDef:
        return ResourceDef(
            resource_type=d["type"],
            name=d["name"],
            note=d.get("note"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"type": self.resource_type, "name": self.name}
        if self.note is not None:
            result["note"] = self.note
        return result


@dataclass
class BettingRound:
    actions: list[str] = field(default_factory=list)
    ends_when: str | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> BettingRound:
        return BettingRound(
            actions=d.get("actions", []),
            ends_when=d.get("ends_when"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.actions:
            out["actions"] = self.actions
        if self.ends_when is not None:
            out["ends_when"] = self.ends_when
        return out


# ---------------------------------------------------------------------------
# Players  (Rust: enum { Named(Vec<String>), Range { min, max } })
# ---------------------------------------------------------------------------

@dataclass
class PlayerRange:
    min: int
    max: int


Players = Union[list[str], PlayerRange]


def _players_from_raw(raw: object) -> Players:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        if "min" not in raw or "max" not in raw:
            raise ValueError(
                f"player range dict must contain 'min' and 'max' keys, got {raw!r}"
            )
        p_min = raw["min"]
        p_max = raw["max"]
        if not isinstance(p_min, int) or not isinstance(p_max, int):
            raise ValueError(
                f"player range min/max must be integers, got min={p_min!r}, max={p_max!r}"
            )
        if p_min < 1 or p_max < 1:
            raise ValueError(
                f"player range values must be at least 1, got min={p_min}, max={p_max}"
            )
        if p_min > p_max:
            raise ValueError(
                f"player range min ({p_min}) must not exceed max ({p_max})"
            )
        return PlayerRange(min=p_min, max=p_max)
    raise ValueError(f"invalid players value: {raw!r}")


def _players_to_raw(p: Players) -> object:
    if isinstance(p, list):
        return p
    return {"min": p.min, "max": p.max}


# ---------------------------------------------------------------------------
# GameMetadata
# ---------------------------------------------------------------------------

@dataclass
class GameMetadata:
    name: str
    players: Players
    information: InformationTypeLiteral | None = None
    note: str | None = None

    # Keys the schema permits here but this dataclass does not model:
    # see _extra_keys. An attribution notice lives here until typed.
    extra: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> GameMetadata:
        if "name" not in d:
            raise ValueError("game metadata dict missing required 'name' key")
        if "players" not in d:
            raise ValueError("game metadata dict missing required 'players' key")
        return GameMetadata(
            name=d["name"],
            players=_players_from_raw(d["players"]),
            information=d.get("information"),
            note=d.get("note"),
            extra=_extra_keys(GameMetadata, d),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "players": _players_to_raw(self.players),
        }
        if self.information is not None:
            out["information"] = self.information
        if self.note is not None:
            out["note"] = self.note
        out.update(self.extra)
        return out


# ---------------------------------------------------------------------------
# GameDefinition  (top-level)
# ---------------------------------------------------------------------------

@dataclass
class GameDefinition:
    game: GameMetadata
    zones: dict[str, Zone]
    components: dict[str, Component]
    turn_order: TurnOrder
    end_conditions: list[EndCondition]
    authority: Authority
    phases: list[Phase] = field(default_factory=list)
    rules: dict[str, Rule] = field(default_factory=dict)
    library: dict[str, str | dict] = field(default_factory=dict)
    wasm_module: str | None = None
    hand_rankings: list[str] = field(default_factory=list)
    betting_round: BettingRound | None = None
    notation: dict[str, Any] | None = None
    partnerships: list[list[str]] = field(default_factory=list)
    visibility_transitions: list[VisibilityTransitionRule] = field(default_factory=list)
    triggers: dict[str, TriggerDef] = field(default_factory=dict)
    resources: dict[str, ResourceDef] = field(default_factory=dict)
    groups: dict[str, Group] = field(default_factory=dict)
    presentation: Presentation | None = None

    @classmethod
    def from_json(cls, json_str: str, *, validate_schema: bool = True) -> GameDefinition:
        """Parse a GameDefinition from a JSON string.

        Args:
            json_str: JSON string to parse.
            validate_schema: If True (default), validate against the JSON Schema
                before parsing into dataclasses.
        """
        from baize.error import ParseError

        try:
            raw = json.loads(json_str)
        except json.JSONDecodeError as exc:
            raise ParseError(str(exc)) from exc

        if validate_schema:
            _validate_against_schema(raw)

        return cls._from_dict(raw)

    @classmethod
    def _from_dict(cls, d: dict[str, Any]) -> GameDefinition:
        from baize.error import ParseError

        try:
            for required in ("game", "zones", "components", "turn_order",
                             "end_conditions", "authority"):
                if required not in d:
                    raise KeyError(f"game definition missing required key: {required!r}")
            zones = {k: Zone.from_dict(v) for k, v in d["zones"].items()}
            components = {k: Component.from_dict(v) for k, v in d["components"].items()}
            phases = [Phase.from_dict(p) for p in d.get("phases", [])]
            rules = {k: Rule.from_dict(v) for k, v in d.get("rules", {}).items()}
            end_conds = [EndCondition.from_dict(e) for e in d["end_conditions"]]
            br_raw = d.get("betting_round")
            betting_round = BettingRound.from_dict(br_raw) if br_raw is not None else None

            vis_transitions = [
                VisibilityTransitionRule.from_dict(vt)
                for vt in d.get("visibility_transitions", [])
            ]

            triggers = {
                k: TriggerDef.from_dict(v)
                for k, v in d.get("triggers", {}).items()
            }

            resources = {
                k: ResourceDef.from_dict(v)
                for k, v in d.get("resources", {}).items()
            }

            groups = {
                k: Group.from_dict(v) for k, v in d.get("groups", {}).items()
            }

            raw_presentation = d.get("presentation")
            presentation = (
                Presentation.from_dict(raw_presentation) if raw_presentation else None
            )

            defn = cls(
                game=GameMetadata.from_dict(d["game"]),
                zones=zones,
                components=components,
                turn_order=TurnOrder.from_dict(d["turn_order"]),
                end_conditions=end_conds,
                authority=Authority.from_dict(d["authority"]),
                phases=phases,
                rules=rules,
                library=d.get("library", {}),
                wasm_module=d.get("wasm_module"),
                hand_rankings=d.get("hand_rankings", []),
                betting_round=betting_round,
                notation=d.get("notation"),
                partnerships=d.get("partnerships", []),
                visibility_transitions=vis_transitions,
                triggers=triggers,
                resources=resources,
                groups=groups,
                presentation=presentation,
            )
            defn.validate()
            return defn
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ParseError(str(exc)) from exc

    def validate(self) -> None:
        """Semantic validation: resource limits to prevent computational DoS."""
        from baize.error import ValidationError

        # Game name must be a non-empty string
        if not isinstance(self.game.name, str) or not self.game.name.strip():
            raise ValidationError("game name must be a non-empty string")

        # Player count limits (max 100)
        if isinstance(self.game.players, list):
            if len(self.game.players) > 100:
                raise ValidationError(
                    f"too many players: {len(self.game.players)} exceeds maximum (100)"
                )
        elif isinstance(self.game.players, PlayerRange):
            if self.game.players.max > 100:
                raise ValidationError(
                    f"max players {self.game.players.max} exceeds maximum (100)"
                )

        # Grid dimension limits (max 1000 per axis for dense grids)
        for name, zone in self.zones.items():
            if zone.zone_type in ("grid", "hex_grid") and zone.dimensions is not None:
                if zone.storage == "sparse":
                    continue  # sparse grids allow large dimensions
                if isinstance(zone.dimensions, list):
                    dims = zone.dimensions
                elif isinstance(zone.dimensions, int):
                    dims = [zone.dimensions, zone.dimensions]
                else:
                    raise ValidationError(
                        f"zone {name!r} dimensions must be a list or int, "
                        f"got {type(zone.dimensions).__name__}"
                    )
                for i, d in enumerate(dims):
                    if isinstance(d, (int, float)) and d > 1000:
                        raise ValidationError(
                            f"zone {name!r} dimension[{i}] = {d} exceeds maximum (1000)"
                        )

        # Total component count (max 10,000)
        if isinstance(self.game.players, list):
            player_count = max(len(self.game.players), 1)
        elif isinstance(self.game.players, PlayerRange):
            player_count = max(self.game.players.max, 1)
        else:
            player_count = 1
        total = 0
        for comp in self.components.values():
            if comp.count is None:
                base = 1
            elif comp.count == "unlimited":
                base = 1
            elif isinstance(comp.count, int) and comp.count > 0:
                base = comp.count
            else:
                base = 1
            multiplier = player_count if comp.owner == "per_player" else 1
            total += base * multiplier
        if total > 10_000:
            raise ValidationError(
                f"total component count {total} exceeds maximum (10000)"
            )

        # Visibility transition validation
        valid_vis_values = {"public", "hidden"}
        for vt in self.visibility_transitions:
            if vt.zone not in self.zones:
                raise ValidationError(
                    f"visibility_transition references unknown zone {vt.zone!r}"
                )
            if vt.new_visibility not in valid_vis_values:
                raise ValidationError(
                    f"visibility_transition new_visibility must be "
                    f"'public' or 'hidden', got {vt.new_visibility!r}"
                )
            # A transition is applied when its phase is entered and at no
            # other time, so one without a phase can never fire, and one
            # naming a phase this game does not have cannot either. The
            # trigger field is a note for a reader and is deliberately not
            # evaluated: the two engines implement different subsets of
            # CEL, and disagreeing about visibility would show two clients
            # different states.
            if vt.phase is None:
                raise ValidationError(
                    f"visibility_transition on zone {vt.zone!r} has no phase, "
                    f"so it could never be applied"
                )
            if not any(phase.name == vt.phase for phase in self.phases):
                raise ValidationError(
                    f"visibility_transition references unknown phase {vt.phase!r}"
                )

        # Every audience a zone names must be one this model can account
        # for. Before this check a role that was neither "owner", nor
        # "others", nor a seat fell through to a comparison against the
        # viewer's name, failed for everyone, and hid the zone in silence, so
        # a deliberate group and a typo for "owner" were indistinguishable and
        # neither produced an error.
        seats: set[str] = (
            set(self.game.players) if isinstance(self.game.players, list) else set()
        )
        for zone_name, zone in self.zones.items():
            if not isinstance(zone.visibility, PrivateVisibility):
                continue
            role = zone.visibility.private
            if role in ("owner", "others") or role in seats or role in self.groups:
                continue
            raise ValidationError(
                f"zone {zone_name!r} is private to {role!r}, which is not "
                f'"owner", not "others", not a declared player and not a '
                f"declared group, so the zone would be hidden from everyone"
            )

        for group_name, group in self.groups.items():
            if group.determined_by not in self.zones:
                raise ValidationError(
                    f"group {group_name!r} is determined_by "
                    f"{group.determined_by!r}, which is not a declared zone"
                )
            used = any(
                isinstance(z.visibility, PrivateVisibility)
                and z.visibility.private == group_name
                for z in self.zones.values()
            )
            if not used:
                raise ValidationError(
                    f"group {group_name!r} is declared and no zone is private "
                    f"to it, so nothing it says can take effect"
                )

        # Presentation names zones, components and players that must exist.
        #
        # A presentation block changes no rule, so a mistake in one cannot
        # corrupt a game -- it can only fail to draw, silently, in a client
        # nobody is watching with a debugger. That is the argument for
        # checking it here rather than leaving it to each renderer: a
        # misspelled zone name should be caught once, at load, and not become
        # a blank corner of a board in two clients independently.
        if self.presentation is not None:
            self._validate_presentation(self.presentation, seats)

        # Partnership validation
        if self.partnerships:
            seen_players: set[str] = set()
            player_names_set: set[str] = set()
            if isinstance(self.game.players, list):
                player_names_set = set(self.game.players)
            for team in self.partnerships:
                for p in team:
                    if p in seen_players:
                        raise ValidationError(
                            f"player {p!r} appears in multiple partnerships"
                        )
                    seen_players.add(p)
                    if player_names_set and p not in player_names_set:
                        raise ValidationError(
                            f"partnership player {p!r} not in game player list"
                        )

        # Authority: every argument must name something. The schema enforces
        # the grammar's shape as a pattern; only here is there a definition to
        # resolve references against.
        known: set[str] = set(self.zones) | set(self.components)
        if isinstance(self.game.players, list):
            known |= set(self.game.players)
        self.authority.check_references(known)
        self.authority.check_classes()

        # A phase that declares a server_action is saying the server does that
        # thing, so authority.server_only -- which exists to enumerate exactly
        # what the server does -- must name it. Twenty phases across the
        # corpus declared one that appeared nowhere in the list, and nothing
        # could report it. A wasm: action is satisfied by wasm_required
        # instead: the server runs the module, and the list naming module work
        # is the one that should hold it.
        for phase in self.phases:
            actions = phase.server_action
            if actions is None:
                continue
            for action in [actions] if isinstance(actions, str) else actions:
                verb = Authority.parse_entry(action)[0]
                if not verb or " " in verb:
                    continue
                lists = [self.authority.server_only]
                if verb.startswith("wasm:"):
                    lists.append(self.authority.wasm_required)
                bare = verb.removeprefix("wasm:")
                if any(
                    Authority.parse_entry(e)[0] in (verb, bare)
                    for lst in lists
                    for e in lst
                ):
                    continue
                raise ValidationError(
                    f"phase {phase.name!r} declares server_action {verb!r}, "
                    "which is not in authority.server_only"
                )

    def _validate_presentation(self, p: Presentation, seats: set[str]) -> None:
        """Check that presentation names things that exist.

        Mirrors ``GameDefinition::validate`` in ``engine/src/definition.rs``:
        both engines must reject the same definitions, or a game loads in one
        and not the other.
        """
        from baize.error import ValidationError

        for zone_name, layout in p.table.items():
            if zone_name not in self.zones:
                raise ValidationError(
                    f"presentation.table places zone {zone_name!r}, which is "
                    f"not a declared zone"
                )
            if layout.at is not None:
                # The schema fixes the length; a hand-built definition that
                # skipped it still must not reach a renderer.
                if len(layout.at) != 4:
                    raise ValidationError(
                        f"presentation.table[{zone_name!r}].at must be "
                        f"[x, y, width, height], got {len(layout.at)} values"
                    )
                if not all(math.isfinite(v) for v in layout.at):
                    raise ValidationError(
                        f"presentation.table[{zone_name!r}].at must be finite"
                    )
                if layout.at[2] <= 0 or layout.at[3] <= 0:
                    raise ValidationError(
                        f"presentation.table[{zone_name!r}].at has width "
                        f"{layout.at[2]} and height {layout.at[3]}, both of "
                        f"which must be > 0"
                    )
            for site, xy in layout.sites.items():
                if len(xy) != 2 or not all(math.isfinite(v) for v in xy):
                    raise ValidationError(
                        f"presentation.table[{zone_name!r}].sites[{site!r}] "
                        f"must be a finite [x, y]"
                    )
            # `seat` names whose instance of a per-player zone is meant, so it
            # is only meaningful on one, and the two reserved words are the
            # viewer-relative readings.
            if layout.seat is not None:
                if not self.zones[zone_name].per_player:
                    raise ValidationError(
                        f"presentation.table[{zone_name!r}] names seat "
                        f"{layout.seat!r}, but that zone is not per_player, so "
                        f"there is only one of it"
                    )
                known = (
                    layout.seat in ("self", "opponents")
                    or layout.seat in seats
                    or layout.seat in self.groups
                )
                if not known:
                    raise ValidationError(
                        f"presentation.table[{zone_name!r}] names seat "
                        f'{layout.seat!r}, which is neither "self", '
                        f'"opponents", a declared player, nor a declared group'
                    )
        for name in p.appearance:
            if name not in self.components:
                raise ValidationError(
                    f"presentation.appearance describes {name!r}, which is not "
                    f"a declared component"
                )
        if p.interaction is not None:
            for zone_name in p.interaction.gestures:
                if zone_name not in self.zones:
                    raise ValidationError(
                        f"presentation.interaction.gestures names zone "
                        f"{zone_name!r}, which is not declared"
                    )
            for action, steps in p.interaction.sequences.items():
                if not steps:
                    raise ValidationError(
                        f"presentation.interaction.sequences[{action!r}] has no "
                        f"steps, so it asks for nothing"
                    )
                for n, step in enumerate(steps):
                    if step.pick == "component":
                        zone = step.from_zone
                        if zone is None:
                            raise ValidationError(
                                f"presentation.interaction.sequences[{action!r}] "
                                f'step {n} picks a component and says no "from" '
                                f"zone"
                            )
                    elif step.pick == "site":
                        zone = step.in_zone
                        if zone is None:
                            raise ValidationError(
                                f"presentation.interaction.sequences[{action!r}] "
                                f'step {n} picks a site and says no "in" zone'
                            )
                    else:
                        zone = None
                    if zone is not None and zone not in self.zones:
                        raise ValidationError(
                            f"presentation.interaction.sequences[{action!r}] "
                            f"step {n} names zone {zone!r}, which is not declared"
                        )
                    if step.pick == "option" and not step.options:
                        raise ValidationError(
                            f"presentation.interaction.sequences[{action!r}] "
                            f"step {n} picks an option and offers none"
                        )
                    if step.range is not None and (
                        len(step.range) != 2 or step.range[0] > step.range[1]
                    ):
                        raise ValidationError(
                            f"presentation.interaction.sequences[{action!r}] "
                            f"step {n} has range {step.range!r}, which is not "
                            f"[minimum, maximum]"
                        )

    def to_json(self, indent: int | None = 2) -> str:
        """Serialize to a JSON string."""
        return json.dumps(self._to_dict(), indent=indent)

    def _to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "game": self.game.to_dict(),
            "zones": {k: v.to_dict() for k, v in self.zones.items()},
            "components": {k: v.to_dict() for k, v in self.components.items()},
            "turn_order": self.turn_order.to_dict(),
            "end_conditions": [e.to_dict() for e in self.end_conditions],
            "authority": self.authority.to_dict(),
        }
        if self.phases:
            out["phases"] = [p.to_dict() for p in self.phases]
        if self.rules:
            out["rules"] = {k: v.to_dict() for k, v in self.rules.items()}
        if self.wasm_module is not None:
            out["wasm_module"] = self.wasm_module
        if self.hand_rankings:
            out["hand_rankings"] = self.hand_rankings
        if self.betting_round is not None:
            out["betting_round"] = self.betting_round.to_dict()
        if self.notation is not None:
            out["notation"] = self.notation
        if self.partnerships:
            out["partnerships"] = self.partnerships
        if self.visibility_transitions:
            out["visibility_transitions"] = [
                vt.to_dict() for vt in self.visibility_transitions
            ]
        if self.triggers:
            out["triggers"] = {k: v.to_dict() for k, v in self.triggers.items()}
        if self.resources:
            out["resources"] = {k: v.to_dict() for k, v in self.resources.items()}
        if self.library:
            # Parsed since the field existed and never emitted, so every
            # export silently dropped it. Rust has always written it out.
            out["library"] = self.library
        if self.groups:
            out["groups"] = {k: v.to_dict() for k, v in self.groups.items()}
        if self.presentation is not None:
            presentation = self.presentation.to_dict()
            if presentation:
                out["presentation"] = presentation
        return out
