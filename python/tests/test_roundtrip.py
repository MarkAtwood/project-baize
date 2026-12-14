"""Serialization round-trip integrity tests.

Verify: parse -> serialize -> parse -> serialize produces identical output
for all game definitions in games/*.json.

The first parse may normalize the data (e.g. dropping defaults). The invariant
is that the second round-trip is identical to the first — i.e. the
from_dict/to_dict cycle is idempotent once the data has passed through the
typed model.
"""

import json
from pathlib import Path

import pytest

from baize.definition import GameDefinition

GAMES_DIR = Path(__file__).resolve().parent.parent.parent / "games"

GAME_FILES = sorted(GAMES_DIR.glob("*.json"))


@pytest.fixture(params=GAME_FILES, ids=[f.stem for f in GAME_FILES])
def game_json(request: pytest.FixtureRequest) -> tuple[str, str]:
    """Return (game_name, raw_json_string) for each game file."""
    path: Path = request.param
    return path.stem, path.read_text(encoding="utf-8")


def test_game_files_found() -> None:
    """Sanity check: we found at least one game JSON file."""
    assert len(GAME_FILES) > 0, f"no game JSON files found in {GAMES_DIR}"


def test_definition_dict_roundtrip(game_json: tuple[str, str]) -> None:
    """parse -> to_dict -> parse -> to_dict produces identical dicts."""
    name, raw_json = game_json

    # First pass: raw JSON -> GameDefinition -> dict
    def1 = GameDefinition.from_json(raw_json, validate_schema=False)
    dict1 = def1._to_dict()

    # Second pass: dict -> GameDefinition -> dict
    def2 = GameDefinition._from_dict(dict1)
    dict2 = def2._to_dict()

    assert dict1 == dict2, (
        f"[{name}] dict round-trip not identical.\n"
        f"Keys only in first: {set(dict1) - set(dict2)}\n"
        f"Keys only in second: {set(dict2) - set(dict1)}"
    )


def test_definition_json_string_roundtrip(game_json: tuple[str, str]) -> None:
    """parse -> to_dict -> JSON string -> parse -> to_dict -> JSON string is identical."""
    name, raw_json = game_json

    # First pass
    def1 = GameDefinition.from_json(raw_json, validate_schema=False)
    dict1 = def1._to_dict()
    json1 = json.dumps(dict1, sort_keys=True, ensure_ascii=False)

    # Second pass
    reparsed = json.loads(json1)
    def2 = GameDefinition._from_dict(reparsed)
    dict2 = def2._to_dict()
    json2 = json.dumps(dict2, sort_keys=True, ensure_ascii=False)

    assert json1 == json2, (
        f"[{name}] JSON string round-trip not bitwise identical.\n"
        f"len(json1)={len(json1)}, len(json2)={len(json2)}"
    )


def test_definition_to_json_method_roundtrip(game_json: tuple[str, str]) -> None:
    """to_json() -> from_json() -> to_json() produces identical output."""
    name, raw_json = game_json

    # First pass
    def1 = GameDefinition.from_json(raw_json, validate_schema=False)
    serialized1 = def1.to_json(indent=None)

    # Second pass
    def2 = GameDefinition.from_json(serialized1, validate_schema=False)
    serialized2 = def2.to_json(indent=None)

    assert serialized1 == serialized2, (
        f"[{name}] to_json() round-trip not identical"
    )


def _leaf_paths(node: object, path: str = "") -> set[str]:
    """Every path in a definition that carries data.

    Empty containers and None are skipped: dropping those is the
    normalization the idempotence test above allows for.
    """
    out: set[str] = set()
    if isinstance(node, dict):
        for k, v in node.items():
            out |= _leaf_paths(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            out |= _leaf_paths(v, f"{path}[{i}]")
    elif node is not None and node != "" and node != []:
        out.add(path)
    return out


def test_first_pass_loses_no_field(game_json: tuple[str, str]) -> None:
    """No key with data in the source is missing after ONE round trip.

    The idempotence test above cannot catch a dropped field, because the
    first parse is where a field is dropped and the test only compares the
    passes after it. That blind spot hid three real bugs: `library` was
    parsed and never written, `note` on a phase was dropped by both engines
    -- which the Rust round-trip test also passed, both sides losing it
    identically -- and `authority.trust_mode` was dropped by Python while
    Rust kept it. Agreeing to lose data is not agreement. The third field
    has since been deleted outright, nothing ever having read it.
    """
    name, raw_json = game_json
    source = json.loads(raw_json)
    parsed = json.loads(
        GameDefinition.from_json(raw_json, validate_schema=False).to_json()
    )
    # $schema points at the JSON Schema and is not game data.
    lost = {
        p for p in _leaf_paths(source) - _leaf_paths(parsed)
        if p != ".$schema"
    }
    assert not lost, (
        f"[{name}] round trip lost {len(lost)} field(s): "
        f"{sorted(lost)[:12]}"
    )
