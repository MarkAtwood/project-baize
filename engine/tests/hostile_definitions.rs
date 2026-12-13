//! Tests for hostile/malformed game definitions.
//!
//! Verifies the engine rejects or handles gracefully:
//! - Empty JSON, wrong types, binary garbage
//! - Absurd grid dimensions, zero/negative dimensions
//! - Too many players (>100), too many components (>10000)
//! - Very long strings, missing required fields
//! - Null in required positions

use baize_engine::definition::GameDefinition;
use baize_engine::error::BaizeError;

fn minimal_json() -> serde_json::Value {
    serde_json::json!({
        "game": {
            "name": "Test",
            "players": ["A", "B"],
            "information": "perfect"
        },
        "zones": {
            "board": {
                "zone_type": "grid",
                "dimensions": [3, 3],
                "visibility": "public"
            }
        },
        "components": {
            "piece": {
                "owner": "per_player",
                "count": "unlimited"
            }
        },
        "turn_order": {
            "type": "alternating",
            "players": ["A", "B"]
        },
        "end_conditions": [
            { "result": "draw", "condition": "board_is_full" }
        ],
        "authority": {
            "server_only": [],
            "client_verifiable": ["all"]
        }
    })
}

// -----------------------------------------------------------------------
// Empty and structurally wrong JSON
// -----------------------------------------------------------------------

#[test]
fn reject_empty_json_object() {
    let result = GameDefinition::from_json("{}");
    assert!(result.is_err());
}

#[test]
fn reject_empty_string() {
    let result = GameDefinition::from_json("");
    assert!(result.is_err());
}

#[test]
fn reject_json_array() {
    let result = GameDefinition::from_json("[1, 2, 3]");
    assert!(result.is_err());
}

#[test]
fn reject_json_number() {
    let result = GameDefinition::from_json("42");
    assert!(result.is_err());
}

#[test]
fn reject_json_string() {
    let result = GameDefinition::from_json(r#""hello""#);
    assert!(result.is_err());
}

#[test]
fn reject_json_null() {
    let result = GameDefinition::from_json("null");
    assert!(result.is_err());
}

#[test]
fn reject_json_true() {
    let result = GameDefinition::from_json("true");
    assert!(result.is_err());
}

// -----------------------------------------------------------------------
// Binary garbage
// -----------------------------------------------------------------------

#[test]
fn reject_binary_garbage_ascii() {
    let result = GameDefinition::from_json("\x00\x01\x02\x03 garbage !@#$%^");
    assert!(result.is_err());
}

#[test]
fn reject_binary_garbage_from_bytes() {
    let garbage: &[u8] = &[0xFE, 0xFF, 0x00, 0x80, 0x90, 0xAB];
    let lossy = String::from_utf8_lossy(garbage);
    let result = GameDefinition::from_json(&lossy);
    assert!(result.is_err());
}

// -----------------------------------------------------------------------
// Wrong types for known fields
// -----------------------------------------------------------------------

#[test]
fn reject_players_as_number() {
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!(42);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_players_as_string() {
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!("two");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_zones_as_array() {
    let mut v = minimal_json();
    v["zones"] = serde_json::json!([1, 2, 3]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_end_conditions_as_string() {
    let mut v = minimal_json();
    v["end_conditions"] = serde_json::json!("none");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_dimensions_as_string() {
    let mut v = minimal_json();
    v["zones"]["board"]["dimensions"] = serde_json::json!("big");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_turn_order_type_as_number() {
    let mut v = minimal_json();
    v["turn_order"]["type"] = serde_json::json!(999);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

// -----------------------------------------------------------------------
// Missing required fields
// -----------------------------------------------------------------------

#[test]
fn reject_missing_game_field() {
    let mut v = minimal_json();
    v.as_object_mut().unwrap().remove("game");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_missing_zones_field() {
    let mut v = minimal_json();
    v.as_object_mut().unwrap().remove("zones");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_missing_end_conditions() {
    let mut v = minimal_json();
    v.as_object_mut().unwrap().remove("end_conditions");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_missing_authority() {
    let mut v = minimal_json();
    v.as_object_mut().unwrap().remove("authority");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_missing_turn_order() {
    let mut v = minimal_json();
    v.as_object_mut().unwrap().remove("turn_order");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_missing_components() {
    let mut v = minimal_json();
    v.as_object_mut().unwrap().remove("components");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_empty_end_conditions() {
    let mut v = minimal_json();
    v["end_conditions"] = serde_json::json!([]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

// -----------------------------------------------------------------------
// Null in required positions
// -----------------------------------------------------------------------

#[test]
fn reject_null_game() {
    let mut v = minimal_json();
    v["game"] = serde_json::Value::Null;
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_null_game_name() {
    let mut v = minimal_json();
    v["game"]["name"] = serde_json::Value::Null;
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_null_players() {
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::Value::Null;
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_null_zones() {
    let mut v = minimal_json();
    v["zones"] = serde_json::Value::Null;
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

// -----------------------------------------------------------------------
// Absurd grid dimensions
// -----------------------------------------------------------------------

#[test]
fn reject_dimension_zero() {
    let mut v = minimal_json();
    v["zones"]["board"]["dimensions"] = serde_json::json!([0, 3]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_both_dimensions_zero() {
    let mut v = minimal_json();
    v["zones"]["board"]["dimensions"] = serde_json::json!([0, 0]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_dimension_1001() {
    let mut v = minimal_json();
    v["zones"]["board"]["dimensions"] = serde_json::json!([1001, 1]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_dimension_million() {
    let mut v = minimal_json();
    v["zones"]["board"]["dimensions"] = serde_json::json!([1000000, 1000000]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_dimension_u32_max() {
    let mut v = minimal_json();
    v["zones"]["board"]["dimensions"] = serde_json::json!([4294967295u64, 1]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn accept_dimension_at_limit() {
    let mut v = minimal_json();
    v["zones"]["board"]["dimensions"] = serde_json::json!([1000, 1000]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_ok());
}

#[test]
fn accept_dimension_1x1() {
    let mut v = minimal_json();
    v["zones"]["board"]["dimensions"] = serde_json::json!([1, 1]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_ok());
}

// -----------------------------------------------------------------------
// Player count limits
// -----------------------------------------------------------------------

#[test]
fn reject_empty_player_list() {
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!([]);
    v["turn_order"]["players"] = serde_json::json!([]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_101_named_players() {
    let names: Vec<String> = (0..101).map(|i| format!("p{i}")).collect();
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!(&names);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_player_range_zero_min() {
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!({"min": 0, "max": 4});
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

#[test]
fn reject_player_range_inverted() {
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!({"min": 10, "max": 2});
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
}

// -----------------------------------------------------------------------
// Component count limits
// -----------------------------------------------------------------------

#[test]
fn reject_component_count_exceeds_10000() {
    let mut v = minimal_json();
    // Single component type with count 10001
    v["components"] = serde_json::json!({
        "stone": { "count": 10001 }
    });
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_per_player_component_overflow() {
    // 100 players x 101 each = 10100 > 10000
    let names: Vec<String> = (0..100).map(|i| format!("p{i}")).collect();
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!(&names);
    v["turn_order"]["players"] = serde_json::json!(&names);
    v["components"] = serde_json::json!({
        "piece": { "owner": "per_player", "count": 101 }
    });
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

// -----------------------------------------------------------------------
// Long strings
// -----------------------------------------------------------------------

#[test]
fn reject_empty_game_name() {
    let mut v = minimal_json();
    v["game"]["name"] = serde_json::json!("");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_whitespace_only_game_name() {
    let mut v = minimal_json();
    v["game"]["name"] = serde_json::json!("   ");
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn accept_very_long_game_name() {
    // A 1MB name is unusual but not structurally invalid after parsing
    let long_name = "A".repeat(1_000_000);
    let mut v = minimal_json();
    v["game"]["name"] = serde_json::json!(long_name);
    let result = GameDefinition::from_value(v);
    assert!(result.is_ok());
}

#[test]
fn reject_empty_player_name() {
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!(["", "B"]);
    v["turn_order"]["players"] = serde_json::json!(["", "B"]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn reject_duplicate_player_names() {
    let mut v = minimal_json();
    v["game"]["players"] = serde_json::json!(["Alice", "Alice"]);
    v["turn_order"]["players"] = serde_json::json!(["Alice", "Alice"]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

// -----------------------------------------------------------------------
// Grid zone without dimensions
// -----------------------------------------------------------------------

#[test]
fn reject_grid_zone_without_dimensions() {
    let mut v = minimal_json();
    v["zones"]["board"] = serde_json::json!({
        "zone_type": "grid",
        "visibility": "public"
    });
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

#[test]
fn accept_dynamic_grid_without_dimensions() {
    let mut v = minimal_json();
    v["zones"]["board"] = serde_json::json!({
        "zone_type": "grid",
        "visibility": "public",
        "dynamic": true
    });
    let result = GameDefinition::from_value(v);
    assert!(result.is_ok());
}

// -----------------------------------------------------------------------
// Turn order references
// -----------------------------------------------------------------------

#[test]
fn reject_turn_order_unknown_player() {
    let mut v = minimal_json();
    v["turn_order"]["players"] = serde_json::json!(["A", "Z"]);
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

// -----------------------------------------------------------------------
// Movement target zone references
// -----------------------------------------------------------------------

#[test]
fn reject_movement_referencing_unknown_zone() {
    let mut v = minimal_json();
    v["components"]["piece"] = serde_json::json!({
        "movement": [
            { "primitive": "move_to", "target_zone": "nonexistent" }
        ]
    });
    let result = GameDefinition::from_value(v);
    assert!(result.is_err());
    let err = result.unwrap_err();
    assert!(matches!(err, BaizeError::Validation(_)));
}

// -----------------------------------------------------------------------
// Audiences that are not seats
//
// A private role that resolves to nobody used to be accepted and then hide
// the zone from everyone, so a deliberate group and a typo for "owner" were
// the same thing and neither produced an error. A group must now be
// declared, which makes the difference visible in the definition.
// -----------------------------------------------------------------------

/// Set `zones.secret` private to `role`, and attach `groups` if given.
fn with_private_zone(role: &str, groups: Option<serde_json::Value>) -> String {
    let mut def = minimal_json();
    def["zones"]["secret"] = serde_json::json!({
        "zone_type": "set",
        "visibility": { "private": role }
    });
    if let Some(g) = groups {
        def["groups"] = g;
    }
    def.to_string()
}

#[test]
fn reject_a_private_role_that_is_neither_seat_nor_group() {
    let err = GameDefinition::from_json(&with_private_zone("spies", None))
        .expect_err("a role resolving to nobody must not be accepted");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("spies")),
        "the error should name the unresolvable role, got {err:?}",
    );
}

#[test]
fn reject_a_misspelling_of_owner() {
    // The case the old model could not distinguish from a group: this once
    // parsed cleanly and hid the zone from every player.
    let err = GameDefinition::from_json(&with_private_zone("ownr", None))
        .expect_err("a typo for owner must not be accepted");
    assert!(matches!(err, BaizeError::Validation(_)), "got {err:?}");
}

#[test]
fn accept_a_private_role_that_names_a_declared_group() {
    let groups = serde_json::json!({
        "spies": { "membership": "secret", "determined_by": "secret" }
    });
    GameDefinition::from_json(&with_private_zone("spies", Some(groups)))
        .expect("a declared group is a legitimate audience");
}

#[test]
fn accept_owner_and_others_and_a_seat_without_any_group() {
    for role in ["owner", "others", "A"] {
        GameDefinition::from_json(&with_private_zone(role, None))
            .unwrap_or_else(|e| panic!("{role:?} should resolve, got {e:?}"));
    }
}

#[test]
fn reject_a_group_whose_determining_zone_does_not_exist() {
    let groups = serde_json::json!({
        "spies": { "membership": "secret", "determined_by": "no_such_zone" }
    });
    let err = GameDefinition::from_json(&with_private_zone("spies", Some(groups)))
        .expect_err("determined_by must name a real zone");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("no_such_zone")),
        "got {err:?}",
    );
}

#[test]
fn reject_a_group_no_zone_is_private_to() {
    // A group nothing uses says nothing, and is more likely a rename left
    // half-finished than a decision.
    let mut def = minimal_json();
    def["groups"] = serde_json::json!({
        "ghosts": { "membership": "secret", "determined_by": "board" }
    });
    let err = GameDefinition::from_json(&def.to_string())
        .expect_err("an unused group must not be accepted");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("ghosts")),
        "got {err:?}",
    );
}

#[test]
fn reject_an_unknown_membership_kind() {
    let groups = serde_json::json!({
        "spies": { "membership": "telepathic", "determined_by": "secret" }
    });
    assert!(
        GameDefinition::from_json(&with_private_zone("spies", Some(groups))).is_err(),
        "membership is an enum of two values",
    );
}

// ---------------------------------------------------------------------------
// Presentation
//
// A presentation block changes no rule, so a mistake in one cannot corrupt a
// game: it can only fail to draw, in a client nobody is watching with a
// debugger. These check that it fails loudly at load instead.
// ---------------------------------------------------------------------------

/// Attach a presentation block to the minimal definition and try to load it.
fn with_presentation(presentation: serde_json::Value) -> Result<GameDefinition, BaizeError> {
    let mut def = minimal_json();
    def["presentation"] = presentation;
    GameDefinition::from_json(&def.to_string())
}

#[test]
fn accept_a_definition_with_no_presentation_at_all() {
    // The whole block is optional: a game must still load without one, since
    // every definition written before presentation existed has none.
    GameDefinition::from_json(&minimal_json().to_string())
        .expect("a definition without presentation must still load");
}

#[test]
fn accept_a_minimal_presentation() {
    with_presentation(serde_json::json!({ "style": "chess" }))
        .expect("naming only a style must be enough");
}

#[test]
fn reject_a_table_placing_a_zone_that_does_not_exist() {
    let err = with_presentation(serde_json::json!({
        "table": { "bored": { "at": [0, 0, 8, 8] } }
    }))
    .expect_err("a misspelled zone must not pass as a placement");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("bored")),
        "got {err:?}",
    );
}

#[test]
fn reject_a_zero_width_placement() {
    // A zone with no width is drawn nowhere, which looks exactly like a
    // renderer bug.
    let err = with_presentation(serde_json::json!({
        "table": { "board": { "at": [0, 0, 0, 8] } }
    }))
    .expect_err("width 0 must not be accepted");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("width")),
        "got {err:?}",
    );
}

#[test]
fn reject_a_negative_height_placement() {
    assert!(
        with_presentation(serde_json::json!({
            "table": { "board": { "at": [0, 0, 8, -3] } }
        }))
        .is_err(),
        "a negative height must not be accepted",
    );
}

#[test]
fn reject_a_placement_that_is_not_four_numbers() {
    assert!(
        with_presentation(serde_json::json!({
            "table": { "board": { "at": [0, 0, 8] } }
        }))
        .is_err(),
        "at must be [x, y, width, height]",
    );
}

#[test]
fn reject_a_seat_on_a_zone_that_is_not_per_player() {
    // Naming a seat on a shared zone means the author believes there is one
    // per player, and there is not: something else is wrong with the file.
    let err = with_presentation(serde_json::json!({
        "table": { "board": { "seat": "self" } }
    }))
    .expect_err("a shared zone has no seats");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("per_player")),
        "got {err:?}",
    );
}

#[test]
fn accept_self_and_opponents_as_seats_on_a_per_player_zone() {
    let mut def = minimal_json();
    def["zones"]["hand"] = serde_json::json!({
        "zone_type": "set",
        "per_player": true,
        "visibility": { "private": "owner" }
    });
    for seat in ["self", "opponents", "A"] {
        def["presentation"] = serde_json::json!({
            "table": { "hand": { "seat": seat, "arrange": "fan" } }
        });
        GameDefinition::from_json(&def.to_string())
            .unwrap_or_else(|e| panic!("seat {seat:?} must be accepted: {e:?}"));
    }
}

#[test]
fn reject_a_seat_that_names_nobody() {
    let mut def = minimal_json();
    def["zones"]["hand"] = serde_json::json!({
        "zone_type": "set",
        "per_player": true,
        "visibility": { "private": "owner" }
    });
    def["presentation"] = serde_json::json!({
        "table": { "hand": { "seat": "Z" } }
    });
    assert!(
        GameDefinition::from_json(&def.to_string()).is_err(),
        "a seat must name self, opponents, a player or a group",
    );
}

#[test]
fn reject_an_appearance_for_a_component_that_does_not_exist() {
    let err = with_presentation(serde_json::json!({
        "appearance": { "peice": { "shape": "circle" } }
    }))
    .expect_err("a misspelled component must not pass as an appearance");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("peice")),
        "got {err:?}",
    );
}

#[test]
fn accept_an_appearance_with_faces() {
    with_presentation(serde_json::json!({
        "appearance": {
            "piece": {
                "shape": "circle",
                "fill": "owner",
                "faces": {
                    "face_up": { "glyph": "\u{2654}" },
                    "face_down": { "fill": "#2b4", "glyph": "" }
                }
            }
        }
    }))
    .expect("faces carry one declaration's face and back");
}

#[test]
fn reject_a_gesture_on_a_zone_that_does_not_exist() {
    assert!(
        with_presentation(serde_json::json!({
            "interaction": { "gestures": { "nowhere": "tap" } }
        }))
        .is_err(),
        "a gesture must name a declared zone",
    );
}

#[test]
fn reject_an_empty_input_sequence() {
    // A sequence with no steps asks the player for nothing and submits
    // nothing, which is a half-written declaration rather than a choice.
    let err = with_presentation(serde_json::json!({
        "interaction": { "sequences": { "build": [] } }
    }))
    .expect_err("an empty sequence must not be accepted");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("build")),
        "got {err:?}",
    );
}

#[test]
fn reject_picking_a_component_from_no_zone() {
    let err = with_presentation(serde_json::json!({
        "interaction": { "sequences": { "play": [{ "pick": "component" }] } }
    }))
    .expect_err("picking a component needs a from zone");
    assert!(
        matches!(err, BaizeError::Validation(ref m) if m.contains("from")),
        "got {err:?}",
    );
}

#[test]
fn reject_picking_a_site_in_no_zone() {
    assert!(
        with_presentation(serde_json::json!({
            "interaction": { "sequences": { "place": [{ "pick": "site" }] } }
        }))
        .is_err(),
        "picking a site needs an in zone",
    );
}

#[test]
fn reject_a_sequence_step_naming_an_undeclared_zone() {
    assert!(
        with_presentation(serde_json::json!({
            "interaction": {
                "sequences": { "play": [{ "pick": "component", "from": "pocket" }] }
            }
        }))
        .is_err(),
        "a step must name a declared zone",
    );
}

#[test]
fn reject_an_option_pick_that_offers_nothing() {
    assert!(
        with_presentation(serde_json::json!({
            "interaction": { "sequences": { "choose": [{ "pick": "option" }] } }
        }))
        .is_err(),
        "an option pick with no options cannot be answered",
    );
}

#[test]
fn reject_an_inverted_number_range() {
    assert!(
        with_presentation(serde_json::json!({
            "interaction": {
                "sequences": { "bid": [{ "pick": "number", "range": [10, 2] }] }
            }
        }))
        .is_err(),
        "range is [minimum, maximum]",
    );
}

#[test]
fn accept_a_multi_step_sequence() {
    // The shape the whole feature exists for: one action, several picks.
    let mut def = minimal_json();
    def["zones"]["hand"] = serde_json::json!({
        "zone_type": "set",
        "per_player": true,
        "visibility": { "private": "owner" }
    });
    def["presentation"] = serde_json::json!({
        "interaction": {
            "gestures": { "hand": "drag", "board": "tap" },
            "sequences": {
                "build": [
                    { "pick": "component", "from": "hand", "prompt": "What?" },
                    { "pick": "site", "in": "board", "prompt": "Where?" },
                    { "pick": "number", "range": [0, 3], "optional": true }
                ]
            }
        }
    });
    GameDefinition::from_json(&def.to_string())
        .expect("a multi-step sequence is the point of the feature");
}

#[test]
fn reject_an_unknown_style() {
    assert!(
        with_presentation(serde_json::json!({ "style": "baroque" })).is_err(),
        "style is an enum of the families a client ships",
    );
}

#[test]
fn reject_an_unknown_arrangement() {
    assert!(
        with_presentation(serde_json::json!({
            "table": { "board": { "arrange": "scattered" } }
        }))
        .is_err(),
        "arrange is an enum",
    );
}

#[test]
fn accept_a_board_image_with_explicit_sites() {
    // The escape hatch: geometry that is a picture rather than a tiling.
    with_presentation(serde_json::json!({
        "table": {
            "board": {
                "at": [0, 0, 10, 8],
                "image": "map.svg",
                "sites": { "london": [3.5, 2.0], "dover": [4.25, 3.5] }
            }
        }
    }))
    .expect("a map is a legitimate board");
}

#[test]
fn reject_a_site_that_is_not_a_pair() {
    assert!(
        with_presentation(serde_json::json!({
            "table": { "board": { "sites": { "london": [3.5] } } }
        }))
        .is_err(),
        "a site is [x, y]",
    );
}

#[test]
fn presentation_survives_a_round_trip() {
    let def = with_presentation(serde_json::json!({
        "style": "cards",
        "table": { "board": { "at": [0.0, 0.0, 8.0, 8.0], "arrange": "sites" } },
        "appearance": { "piece": { "shape": "disc", "fill": "owner" } }
    }))
    .expect("valid");
    let json = serde_json::to_string(&def).expect("serialize");
    let again = GameDefinition::from_json(&json).expect("reload");
    assert_eq!(
        def.presentation, again.presentation,
        "presentation must survive being written and read back",
    );
}

#[test]
fn the_games_that_declare_presentation_load_in_this_engine() {
    // Two definitions in the corpus carry a presentation block: a board game
    // and a card game, chosen so that between them they exercise sites,
    // glyphs, a fan, faces, a seat, a label and a multi-step sequence. If
    // either stops loading, the block has drifted from the engine.
    for name in ["chess", "love-letter"] {
        let path = format!("{}/../games/{name}.json", env!("CARGO_MANIFEST_DIR"));
        let raw = std::fs::read_to_string(&path).expect("read game");
        let def =
            GameDefinition::from_json(&raw).unwrap_or_else(|e| panic!("{name} must load: {e:?}"));
        let p = def
            .presentation
            .unwrap_or_else(|| panic!("{name} declares a presentation block"));
        assert!(p.style.is_some(), "{name} names a style");
        assert!(!p.table.is_empty(), "{name} places at least one zone");
    }
}
