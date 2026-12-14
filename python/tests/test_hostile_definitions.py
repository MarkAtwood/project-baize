"""Tests for hostile/malformed game definitions in Python.

Verifies the engine rejects or handles gracefully:
- Empty dict, None, wrong types
- Absurd dimensions, player counts, component counts
- Missing required fields
- Very long strings
All should raise exceptions, not crash.
"""

from __future__ import annotations

import json

import pytest

from baize.definition import GameDefinition
from baize.error import ParseError, ValidationError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _minimal_data() -> dict:
    return {
        "game": {"name": "Test", "players": ["A", "B"], "information": "perfect"},
        "zones": {
            "board": {"zone_type": "grid", "dimensions": [3, 3], "visibility": "public"}
        },
        "components": {
            "piece": {"owner": "per_player", "count": "unlimited"}
        },
        "turn_order": {"type": "alternating", "players": ["A", "B"]},
        "end_conditions": [{"result": "draw", "condition": "board_is_full"}],
        "authority": {"server_only": [], "client_verifiable": ["all"]},
    }


def _parse(data: dict) -> GameDefinition:
    return GameDefinition.from_json(json.dumps(data), validate_schema=False)


# ===================================================================
# Empty and structurally wrong JSON
# ===================================================================

class TestStructurallyWrong:

    def test_empty_string(self) -> None:
        with pytest.raises(ParseError):
            GameDefinition.from_json("")

    def test_empty_object(self) -> None:
        with pytest.raises((ParseError, KeyError)):
            GameDefinition.from_json("{}")

    def test_json_array(self) -> None:
        with pytest.raises((ParseError, TypeError, AttributeError)):
            GameDefinition.from_json("[1, 2, 3]")

    def test_json_number(self) -> None:
        with pytest.raises((ParseError, TypeError, AttributeError)):
            GameDefinition.from_json("42")

    def test_json_string(self) -> None:
        with pytest.raises((ParseError, TypeError, AttributeError)):
            GameDefinition.from_json('"hello"')

    def test_json_null(self) -> None:
        with pytest.raises((ParseError, TypeError, AttributeError)):
            GameDefinition.from_json("null")

    def test_json_true(self) -> None:
        with pytest.raises((ParseError, TypeError, AttributeError)):
            GameDefinition.from_json("true")

    def test_binary_garbage(self) -> None:
        with pytest.raises(ParseError):
            GameDefinition.from_json("\x00\x01\x02 garbage !@#$%^")


# ===================================================================
# Wrong types for known fields
# ===================================================================

class TestWrongTypes:

    def test_players_as_number(self) -> None:
        data = _minimal_data()
        data["game"]["players"] = 42
        with pytest.raises((ParseError, TypeError, ValueError)):
            _parse(data)

    def test_players_as_string(self) -> None:
        data = _minimal_data()
        data["game"]["players"] = "two"
        with pytest.raises((ParseError, TypeError, ValueError)):
            _parse(data)

    def test_zones_as_array(self) -> None:
        data = _minimal_data()
        data["zones"] = [1, 2, 3]
        with pytest.raises((ParseError, TypeError, AttributeError)):
            _parse(data)

    def test_end_conditions_as_string(self) -> None:
        data = _minimal_data()
        data["end_conditions"] = "none"
        with pytest.raises((ParseError, TypeError)):
            _parse(data)

    def test_dimensions_as_string(self) -> None:
        data = _minimal_data()
        data["zones"]["board"]["dimensions"] = "big"
        # Should raise during zone creation or validation
        with pytest.raises((ParseError, TypeError, ValueError, ValidationError)):
            _parse(data)

    def test_game_name_as_number(self) -> None:
        data = _minimal_data()
        data["game"]["name"] = 999
        # Might parse (Python is lenient with str) but should not crash
        try:
            _parse(data)
        except (ParseError, TypeError, ValueError, ValidationError):
            pass  # Any of these are acceptable rejections


# ===================================================================
# Missing required fields
# ===================================================================

class TestMissingFields:

    def test_missing_game(self) -> None:
        data = _minimal_data()
        del data["game"]
        with pytest.raises((ParseError, KeyError)):
            _parse(data)

    def test_missing_zones(self) -> None:
        data = _minimal_data()
        del data["zones"]
        with pytest.raises((ParseError, KeyError)):
            _parse(data)

    def test_missing_end_conditions(self) -> None:
        data = _minimal_data()
        del data["end_conditions"]
        with pytest.raises((ParseError, KeyError)):
            _parse(data)

    def test_missing_authority(self) -> None:
        data = _minimal_data()
        del data["authority"]
        with pytest.raises((ParseError, KeyError)):
            _parse(data)

    def test_missing_turn_order(self) -> None:
        data = _minimal_data()
        del data["turn_order"]
        with pytest.raises((ParseError, KeyError)):
            _parse(data)

    def test_missing_components(self) -> None:
        data = _minimal_data()
        del data["components"]
        with pytest.raises((ParseError, KeyError)):
            _parse(data)

    def test_missing_game_name(self) -> None:
        data = _minimal_data()
        del data["game"]["name"]
        with pytest.raises((ParseError, KeyError, ValueError)):
            _parse(data)

    def test_missing_game_players(self) -> None:
        data = _minimal_data()
        del data["game"]["players"]
        with pytest.raises((ParseError, KeyError, ValueError)):
            _parse(data)


# ===================================================================
# Null/None in required positions
# ===================================================================

class TestNullValues:

    def test_null_game(self) -> None:
        data = _minimal_data()
        data["game"] = None
        with pytest.raises((ParseError, TypeError, AttributeError)):
            _parse(data)

    def test_null_zones(self) -> None:
        data = _minimal_data()
        data["zones"] = None
        with pytest.raises((ParseError, TypeError, AttributeError)):
            _parse(data)

    def test_null_game_name(self) -> None:
        data = _minimal_data()
        data["game"]["name"] = None
        with pytest.raises((ParseError, TypeError, ValueError, ValidationError)):
            _parse(data)

    def test_null_players(self) -> None:
        data = _minimal_data()
        data["game"]["players"] = None
        with pytest.raises((ParseError, TypeError, ValueError)):
            _parse(data)


# ===================================================================
# Absurd grid dimensions
# ===================================================================

class TestAbsurdDimensions:

    def test_dimension_zero(self) -> None:
        data = _minimal_data()
        data["zones"]["board"]["dimensions"] = [0, 3]
        # May parse but should not allocate huge memory or crash
        try:
            defn = _parse(data)
            # If parsed, dimensions are stored as-is
            assert defn.zones["board"].dimensions is not None
        except (ParseError, ValidationError, ValueError):
            pass  # Acceptable rejection

    def test_dimension_negative(self) -> None:
        data = _minimal_data()
        data["zones"]["board"]["dimensions"] = [-1, -1]
        # Should be rejected or at least not crash
        try:
            _parse(data)
        except (ParseError, ValidationError, ValueError):
            pass  # Acceptable

    def test_dimension_million(self) -> None:
        """[999999, 999999] would allocate ~1 trillion cells. Must reject."""
        data = _minimal_data()
        data["zones"]["board"]["dimensions"] = [999999, 999999]
        with pytest.raises((ValidationError, MemoryError, OverflowError)):
            _parse(data)

    def test_dimension_1001(self) -> None:
        data = _minimal_data()
        data["zones"]["board"]["dimensions"] = [1001, 1]
        with pytest.raises(ValidationError):
            _parse(data)

    def test_dimension_at_limit(self) -> None:
        data = _minimal_data()
        data["zones"]["board"]["dimensions"] = [1000, 1000]
        defn = _parse(data)
        assert defn.zones["board"].dimensions == [1000, 1000]

    def test_dimension_1x1(self) -> None:
        data = _minimal_data()
        data["zones"]["board"]["dimensions"] = [1, 1]
        defn = _parse(data)
        assert defn.zones["board"].dimensions == [1, 1]


# ===================================================================
# Player count limits
# ===================================================================

class TestPlayerLimits:

    def test_too_many_players(self) -> None:
        data = _minimal_data()
        names = [f"p{i}" for i in range(101)]
        data["game"]["players"] = names
        data["turn_order"]["players"] = names
        with pytest.raises(ValidationError):
            _parse(data)

    def test_100_players_ok(self) -> None:
        data = _minimal_data()
        names = [f"p{i}" for i in range(100)]
        data["game"]["players"] = names
        data["turn_order"]["players"] = names
        defn = _parse(data)
        assert len(defn.game.players) == 100

    def test_player_range_too_high(self) -> None:
        data = _minimal_data()
        data["game"]["players"] = {"min": 2, "max": 101}
        with pytest.raises(ValidationError):
            _parse(data)

    def test_player_range_zero_min(self) -> None:
        data = _minimal_data()
        data["game"]["players"] = {"min": 0, "max": 4}
        with pytest.raises((ParseError, ValueError)):
            _parse(data)

    def test_player_range_inverted(self) -> None:
        data = _minimal_data()
        data["game"]["players"] = {"min": 10, "max": 2}
        with pytest.raises((ParseError, ValueError)):
            _parse(data)


# ===================================================================
# Component count limits
# ===================================================================

class TestComponentLimits:

    def test_single_component_exceeds_10000(self) -> None:
        data = _minimal_data()
        data["components"] = {"stone": {"count": 10001}}
        with pytest.raises(ValidationError):
            _parse(data)

    def test_per_player_overflow(self) -> None:
        """100 players x 101 each = 10100 > 10000"""
        data = _minimal_data()
        names = [f"p{i}" for i in range(100)]
        data["game"]["players"] = names
        data["turn_order"]["players"] = names
        data["components"] = {"piece": {"owner": "per_player", "count": 101}}
        with pytest.raises(ValidationError):
            _parse(data)

    def test_within_limit(self) -> None:
        data = _minimal_data()
        data["components"] = {"stone": {"count": 10000}}
        defn = _parse(data)
        assert defn.components["stone"].count == 10000


# ===================================================================
# Long strings
# ===================================================================

class TestLongStrings:

    def test_very_long_game_name(self) -> None:
        """A 1MB name is unusual but should not crash."""
        data = _minimal_data()
        data["game"]["name"] = "A" * 1_000_000
        defn = _parse(data)
        assert len(defn.game.name) == 1_000_000

    def test_very_long_player_name(self) -> None:
        data = _minimal_data()
        long_name = "X" * 100_000
        data["game"]["players"] = [long_name, "B"]
        data["turn_order"]["players"] = [long_name, "B"]
        defn = _parse(data)
        assert len(defn.game.players[0]) == 100_000

    def test_very_long_zone_name(self) -> None:
        data = _minimal_data()
        long_zone = "z" * 100_000
        data["zones"] = {
            long_zone: {"zone_type": "grid", "dimensions": [3, 3], "visibility": "public"}
        }
        defn = _parse(data)
        assert long_zone in defn.zones


# ===================================================================
# Extra/unknown fields do not crash
# ===================================================================

class TestExtraFields:

    def test_extra_top_level_field(self) -> None:
        data = _minimal_data()
        data["completely_unknown"] = "surprise"
        data["another_alien"] = [1, 2, 3]
        defn = _parse(data)
        assert defn.game.name == "Test"

    def test_extra_nested_field(self) -> None:
        data = _minimal_data()
        data["game"]["extra_field"] = {"nested": True}
        defn = _parse(data)
        assert defn.game.name == "Test"


# ---------------------------------------------------------------------------
# Audiences that are not seats
#
# A private role resolving to nobody used to parse cleanly and then hide the
# zone from every player, so a deliberate group and a typo for "owner" were
# indistinguishable and neither was an error. A group must now be declared.
# ---------------------------------------------------------------------------

def _load(data: dict) -> GameDefinition:
    return GameDefinition.from_json(json.dumps(data), validate_schema=False)


def _with_private_zone(role: str, groups: dict | None = None) -> dict:
    data = _minimal_data()
    data["zones"]["secret"] = {
        "zone_type": "set",
        "visibility": {"private": role},
    }
    if groups is not None:
        data["groups"] = groups
    return data


class TestPrivateRoleResolution:
    def test_a_role_that_is_neither_seat_nor_group_is_rejected(self) -> None:
        with pytest.raises((ParseError, ValidationError), match="spies"):
            _load(_with_private_zone("spies"))

    def test_a_misspelling_of_owner_is_rejected(self) -> None:
        # The case the old model could not tell from a group.
        with pytest.raises((ParseError, ValidationError), match="ownr"):
            _load(_with_private_zone("ownr"))

    def test_a_declared_group_is_accepted(self) -> None:
        groups = {"spies": {"membership": "secret", "determined_by": "secret"}}
        defn = _load(_with_private_zone("spies", groups))
        assert defn.groups["spies"].membership == "secret"
        assert defn.groups["spies"].determined_by == "secret"

    @pytest.mark.parametrize("role", ["owner", "others", "A"])
    def test_owner_others_and_a_seat_need_no_group(self, role: str) -> None:
        _load(_with_private_zone(role))

    def test_determined_by_must_name_a_real_zone(self) -> None:
        groups = {"spies": {"membership": "secret", "determined_by": "nowhere"}}
        with pytest.raises((ParseError, ValidationError), match="nowhere"):
            _load(_with_private_zone("spies", groups))

    def test_a_group_no_zone_uses_is_rejected(self) -> None:
        # More likely a rename left half-finished than a decision.
        data = _minimal_data()
        data["groups"] = {"ghosts": {"membership": "secret", "determined_by": "board"}}
        with pytest.raises((ParseError, ValidationError), match="ghosts"):
            _load(data)

    def test_membership_is_an_enum_of_two_values(self) -> None:
        groups = {"spies": {"membership": "telepathic", "determined_by": "secret"}}
        with pytest.raises((ParseError, ValidationError)):
            _load(_with_private_zone("spies", groups))

    def test_groups_round_trip_through_to_dict(self) -> None:
        groups = {
            "holder": {
                "membership": "holder",
                "determined_by": "secret",
                "note": "whoever has the box",
            }
        }
        defn = _load(_with_private_zone("holder", groups))
        assert json.loads(defn.to_json())["groups"] == groups


# ===================================================================
# Presentation
#
# Mirrors the presentation tests in engine/tests/hostile_definitions.rs:
# both engines must reject the same definitions, or a game loads in one and
# not the other. These use validate_schema=False, so they exercise the
# dataclass validation rather than the JSON schema's enums; the schema is
# what rejects an unknown style, and it is checked against the corpus.
# ===================================================================

class TestPresentation:

    @staticmethod
    def _with(presentation: dict) -> dict:
        data = _minimal_data()
        data["presentation"] = presentation
        return data

    def test_no_presentation_at_all_still_loads(self) -> None:
        # Every definition written before presentation existed has none.
        defn = _load(_minimal_data())
        assert defn.presentation is None

    def test_a_style_alone_is_enough(self) -> None:
        defn = _load(self._with({"style": "chess"}))
        assert defn.presentation is not None
        assert defn.presentation.style == "chess"

    def test_table_placing_an_undeclared_zone_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="bored"):
            _load(self._with({"table": {"bored": {"at": [0, 0, 8, 8]}}}))

    def test_zero_width_placement_is_rejected(self) -> None:
        # A zone with no width is drawn nowhere, which looks like a renderer
        # bug rather than a definition error.
        with pytest.raises(ValidationError, match="width"):
            _load(self._with({"table": {"board": {"at": [0, 0, 0, 8]}}}))

    def test_negative_height_placement_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _load(self._with({"table": {"board": {"at": [0, 0, 8, -3]}}}))

    def test_placement_that_is_not_four_numbers_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _load(self._with({"table": {"board": {"at": [0, 0, 8]}}}))

    def test_a_non_finite_placement_is_rejected(self) -> None:
        # json.dumps writes bare Infinity, which json.loads accepts, so this
        # reaches the dataclass and has to be stopped there.
        with pytest.raises(ValidationError):
            _load(self._with({"table": {"board": {"at": [0, 0, float("inf"), 8]}}}))

    def test_seat_on_a_shared_zone_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="per_player"):
            _load(self._with({"table": {"board": {"seat": "self"}}}))

    def test_self_opponents_and_a_player_are_all_seats(self) -> None:
        for seat in ("self", "opponents", "A"):
            data = _minimal_data()
            data["zones"]["hand"] = {
                "zone_type": "set",
                "per_player": True,
                "visibility": {"private": "owner"},
            }
            data["presentation"] = {"table": {"hand": {"seat": seat, "arrange": "fan"}}}
            defn = _load(data)
            assert defn.presentation is not None
            assert defn.presentation.table["hand"].seat == seat

    def test_a_seat_naming_nobody_is_rejected(self) -> None:
        data = _minimal_data()
        data["zones"]["hand"] = {
            "zone_type": "set",
            "per_player": True,
            "visibility": {"private": "owner"},
        }
        data["presentation"] = {"table": {"hand": {"seat": "Z"}}}
        with pytest.raises(ValidationError):
            _load(data)

    def test_appearance_for_an_undeclared_component_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="peice"):
            _load(self._with({"appearance": {"peice": {"shape": "circle"}}}))

    def test_faces_carry_a_face_and_a_back(self) -> None:
        defn = _load(
            self._with(
                {
                    "appearance": {
                        "piece": {
                            "shape": "circle",
                            "fill": "owner",
                            "faces": {
                                "face_up": {"glyph": "♔"},
                                "face_down": {"fill": "#2b4"},
                            },
                        }
                    }
                }
            )
        )
        assert defn.presentation is not None
        faces = defn.presentation.appearance["piece"].faces
        assert faces["face_up"].glyph == "♔"
        assert faces["face_down"].fill == "#2b4"

    def test_gesture_on_an_undeclared_zone_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _load(self._with({"interaction": {"gestures": {"nowhere": "tap"}}}))

    def test_an_empty_sequence_is_rejected(self) -> None:
        # A sequence with no steps asks for nothing and submits nothing.
        with pytest.raises(ValidationError, match="build"):
            _load(self._with({"interaction": {"sequences": {"build": []}}}))

    def test_picking_a_component_from_no_zone_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="from"):
            _load(
                self._with(
                    {"interaction": {"sequences": {"play": [{"pick": "component"}]}}}
                )
            )

    def test_picking_a_site_in_no_zone_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _load(
                self._with({"interaction": {"sequences": {"place": [{"pick": "site"}]}}})
            )

    def test_a_step_naming_an_undeclared_zone_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _load(
                self._with(
                    {
                        "interaction": {
                            "sequences": {
                                "play": [{"pick": "component", "from": "pocket"}]
                            }
                        }
                    }
                )
            )

    def test_an_option_pick_offering_nothing_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _load(
                self._with(
                    {"interaction": {"sequences": {"choose": [{"pick": "option"}]}}}
                )
            )

    def test_an_inverted_number_range_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _load(
                self._with(
                    {
                        "interaction": {
                            "sequences": {"bid": [{"pick": "number", "range": [10, 2]}]}
                        }
                    }
                )
            )

    def test_a_multi_step_sequence_is_accepted(self) -> None:
        # The shape the whole feature exists for: one action, several picks.
        data = _minimal_data()
        data["zones"]["hand"] = {
            "zone_type": "set",
            "per_player": True,
            "visibility": {"private": "owner"},
        }
        data["presentation"] = {
            "interaction": {
                "gestures": {"hand": "drag", "board": "tap"},
                "sequences": {
                    "build": [
                        {"pick": "component", "from": "hand", "prompt": "What?"},
                        {"pick": "site", "in": "board", "prompt": "Where?"},
                        {"pick": "number", "range": [0, 3], "optional": True},
                    ]
                },
            }
        }
        defn = _load(data)
        assert defn.presentation is not None
        steps = defn.presentation.interaction.sequences["build"]  # type: ignore[union-attr]
        assert [s.pick for s in steps] == ["component", "site", "number"]
        assert steps[0].from_zone == "hand"
        assert steps[1].in_zone == "board"

    def test_a_board_image_with_explicit_sites_is_accepted(self) -> None:
        # The escape hatch: geometry that is a picture rather than a tiling.
        defn = _load(
            self._with(
                {
                    "table": {
                        "board": {
                            "at": [0, 0, 10, 8],
                            "image": "map.svg",
                            "sites": {"london": [3.5, 2.0], "dover": [4.25, 3.5]},
                        }
                    }
                }
            )
        )
        assert defn.presentation is not None
        assert defn.presentation.table["board"].sites["london"] == [3.5, 2.0]

    def test_a_site_that_is_not_a_pair_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _load(self._with({"table": {"board": {"sites": {"london": [3.5]}}}}))

    def test_presentation_survives_a_round_trip(self) -> None:
        presentation = {
            "style": "cards",
            "table": {"board": {"at": [0, 0, 8, 8], "arrange": "sites"}},
            "appearance": {"piece": {"shape": "disc", "fill": "owner"}},
            "interaction": {"gestures": {"board": "tap"}},
        }
        defn = _load(self._with(presentation))
        assert json.loads(defn.to_json())["presentation"] == presentation

    def test_a_physical_form_round_trips_on_a_component(self) -> None:
        # docs/spec/components.md documented physical_form for a long time before any
        # schema carried it, so a game could write one and have it silently
        # ignored. It is now parsed, emitted and checked.
        data = _minimal_data()
        data["components"]["piece"]["physical_form"] = "poker_card"
        defn = _load(data)
        assert defn.components["piece"].physical_form == "poker_card"
        assert json.loads(defn.to_json())["components"]["piece"]["physical_form"] == (
            "poker_card"
        )
