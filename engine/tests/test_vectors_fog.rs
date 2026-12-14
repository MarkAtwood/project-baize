//! Run the shared fog-of-war vectors against the Rust engine.
//!
//! `tests/vectors/fog.json` is the contract between
//! `engine/src/visibility.rs` and `python/baize/visibility.py` for cell-level
//! filtering, and `tests/test_vectors_fog.py` is this file's Python
//! counterpart: both read the same cases, so a disagreement between the
//! engines fails both.
//!
//! Fog needs runtime state, not just wire state, so these cases are a
//! separate file from `visibility.json` rather than more cases in it: a case
//! here names a zone and asserts per-cell outcomes, where a visibility case
//! names a zone and asserts which components reach a viewer.
//!
//! No game in the corpus declares `fog_of_war`, which is how the two engines
//! came to disagree in the first place (baize-qlt1). These vectors are the
//! only thing that exercises it.

use std::collections::BTreeSet;

use baize_engine::definition::GameDefinition;
use baize_engine::runtime::{ComponentData, ComponentId, FogState, GameSession};
use baize_engine::state::{CellContents, GameState, GameStatus, ZoneState};
use baize_engine::visibility::{filter_for_viewer, filter_for_viewer_with_fog};
use indexmap::IndexMap;
use serde_json::Value;

fn vectors() -> Value {
    let raw = include_str!("../../tests/vectors/fog.json");
    serde_json::from_str(raw).expect("fog.json must parse")
}

fn coord(text: &str) -> (u32, u32) {
    let (col, row) = text.split_once(',').expect("a 'col,row' coordinate");
    (
        col.trim().parse().expect("a column"),
        row.trim().parse().expect("a row"),
    )
}

fn fog_state(name: &str) -> FogState {
    match name {
        "visible" => FogState::Visible,
        "fogged" => FogState::Fogged,
        "unexplored" => FogState::Unexplored,
        other => panic!("unknown fog state {other}"),
    }
}

/// Build the session the vectors describe: units and fog.
///
/// Terrain comes from the definition's `cell_properties`, which
/// `GameSession::new` loads for us and which is the path a real game uses.
fn build_session(vectors: &Value) -> GameSession {
    let def: GameDefinition = serde_json::from_value(vectors["game_definition"].clone())
        .expect("game_definition must parse");
    let mut session = GameSession::new(def).expect("session init");
    session.runtime.status = GameStatus::InProgress;

    for comp in vectors["setup"]["components"]
        .as_array()
        .expect("components array")
    {
        let cid = session
            .runtime
            .components
            .insert(ComponentData {
                id: ComponentId(0),
                string_id: comp["id"].as_str().expect("an id").to_string(),
                component_type: comp["component_type"]
                    .as_str()
                    .expect("a component type")
                    .to_string(),
                owner: comp["owner"].as_str().map(str::to_string),
                facing: None,
                state: None,
                properties: IndexMap::new(),
                span_cells: Vec::new(),
                orientation: None,
            })
            .expect("component insert");

        let zone_name = comp["zone"].as_str().expect("a zone");
        let (col, row) = coord(comp["cell"].as_str().expect("a cell"));
        session
            .runtime
            .zones
            .get_mut(zone_name)
            .unwrap_or_else(|| panic!("zone {zone_name}"))
            .grid_set(col, row, Some(cid));
    }

    for (zone_name, players) in vectors["setup"]["fog"]
        .as_object()
        .expect("a fog map per zone")
    {
        let zone = session
            .runtime
            .zones
            .get_mut(zone_name.as_str())
            .unwrap_or_else(|| panic!("zone {zone_name}"));
        for (player, cells) in players.as_object().expect("a fog map per player") {
            for (cell, state) in cells.as_object().expect("a state per cell") {
                let (col, row) = coord(cell);
                zone.set_cell_fog(
                    col as i32,
                    row as i32,
                    player,
                    fog_state(state.as_str().expect("a fog state")),
                );
            }
        }
    }

    session
}

/// The viewer's filtered state, as the server would send it.
fn filtered(session: &GameSession, viewer: &str) -> GameState {
    filter_for_viewer_with_fog(
        &session.to_wire_state(),
        viewer,
        &session.definition,
        Some(&session.runtime.zones),
    )
}

fn grid<'a>(state: &'a GameState, zone_name: &str) -> &'a ZoneState {
    state
        .zones
        .get(zone_name)
        .unwrap_or_else(|| panic!("zone {zone_name} on the wire"))
}

fn component_ids(zone: &ZoneState) -> BTreeSet<String> {
    let ZoneState::Grid { cells, .. } = zone else {
        panic!("not a grid");
    };
    let mut ids = BTreeSet::new();
    for contents in cells.values() {
        match contents {
            CellContents::Empty => {}
            CellContents::Single(c) => {
                ids.insert(c.id.clone());
            }
            CellContents::Multiple(stack) => {
                ids.extend(stack.iter().map(|c| c.id.clone()));
            }
        }
    }
    ids
}

fn property_cells(zone: &ZoneState) -> BTreeSet<String> {
    let ZoneState::Grid {
        cell_properties, ..
    } = zone
    else {
        panic!("not a grid");
    };
    cell_properties
        .as_ref()
        .map(|props| props.keys().cloned().collect())
        .unwrap_or_default()
}

fn fog_map(zone: &ZoneState) -> Option<&IndexMap<String, String>> {
    let ZoneState::Grid { cell_fog, .. } = zone else {
        panic!("not a grid");
    };
    cell_fog.as_ref()
}

/// Every assertion every case makes, checked against the live filter.
#[test]
fn fog_vectors_hold() {
    let vectors = vectors();
    let session = build_session(&vectors);
    let cases = vectors["test_cases"].as_array().expect("test_cases array");
    assert!(!cases.is_empty(), "vectors are not empty");

    for case in cases {
        let name = case["name"].as_str().expect("a name");
        let viewer = case["viewer"].as_str().expect("a viewer");
        let zone_name = case["zone"].as_str().expect("a zone");
        let state = filtered(&session, viewer);
        let zone = grid(&state, zone_name);

        if let Some(expected) = case.get("expected_components").and_then(|v| v.as_array()) {
            let want: BTreeSet<String> = expected
                .iter()
                .map(|v| v.as_str().expect("an id").to_string())
                .collect();
            assert_eq!(component_ids(zone), want, "components of {name}");
        }

        if let Some(absent) = case
            .get("expected_components_absent")
            .and_then(|v| v.as_array())
        {
            let present = component_ids(zone);
            for id in absent {
                let id = id.as_str().expect("an id");
                assert!(!present.contains(id), "{id} reached {viewer} in {name}");
            }
        }

        if let Some(expected) = case
            .get("expected_cell_properties")
            .and_then(|v| v.as_array())
        {
            let want: BTreeSet<String> = expected
                .iter()
                .map(|v| v.as_str().expect("a coordinate").to_string())
                .collect();
            assert_eq!(property_cells(zone), want, "cell properties of {name}");
        }

        if let Some(absent) = case
            .get("expected_cell_properties_absent")
            .and_then(|v| v.as_array())
        {
            let present = property_cells(zone);
            for cell in absent {
                let cell = cell.as_str().expect("a coordinate");
                assert!(
                    !present.contains(cell),
                    "terrain at {cell} reached {viewer} in {name}"
                );
            }
        }

        if let Some(expected) = case.get("expected_fog") {
            match (expected, fog_map(zone)) {
                (Value::Null, got) => {
                    assert!(got.is_none(), "a zone without fog must report none: {name}")
                }
                (Value::Object(want), got) => {
                    let got = got.unwrap_or_else(|| panic!("{name} reported no fog at all"));
                    for (cell, state) in want {
                        let state = state.as_str().expect("a fog state");
                        assert_eq!(
                            got.get(cell).map(String::as_str),
                            Some(state),
                            "fog at {cell} in {name}"
                        );
                    }
                }
                (other, _) => {
                    panic!("expected_fog of {name} is neither null nor an object: {other}")
                }
            }
        }

        if let Some(absent) = case.get("expected_fog_absent").and_then(|v| v.as_array()) {
            let got = fog_map(zone);
            for cell in absent {
                let cell = cell.as_str().expect("a coordinate");
                let reported = got.map(|m| m.contains_key(cell)).unwrap_or(false);
                assert!(
                    !reported,
                    "{cell} was reported in {name}; an untouched cell carries no \
                     entry and the client reads default_state from the definition"
                );
            }
        }
    }
}

/// The property the vectors exist to protect, stated once directly.
#[test]
fn no_viewer_learns_another_players_fog() {
    let vectors = vectors();
    let session = build_session(&vectors);

    let alice = filtered(&session, "alice");
    let bob = filtered(&session, "bob");
    let alice_fog = fog_map(grid(&alice, "board"))
        .expect("alice has fog")
        .clone();
    let bob_fog = fog_map(grid(&bob, "board")).expect("bob has fog").clone();

    assert_ne!(alice_fog, bob_fog, "the filter must read the viewer");
    assert_eq!(alice_fog.get("0,0").map(String::as_str), Some("visible"));
    assert_eq!(bob_fog.get("0,0").map(String::as_str), Some("unexplored"));
}

/// The server sees the whole map, fog or no fog.
#[test]
fn the_server_sees_everything() {
    let vectors = vectors();
    let session = build_session(&vectors);
    let state = filtered(&session, "__server__");

    assert_eq!(
        component_ids(grid(&state, "board")),
        ["alice-unit-1", "bob-unit-1", "bob-unit-2"]
            .iter()
            .map(|s| s.to_string())
            .collect::<BTreeSet<_>>()
    );
}

/// `filter_for_viewer` without runtime zones does not cell-filter a fog zone.
///
/// This is the documented behaviour of the no-runtime call: a caller replaying
/// a wire transcript has no fog to apply, and must not be handed a
/// half-applied one. The Python signature makes the same promise with a
/// defaulted argument.
#[test]
fn without_runtime_zones_a_fog_zone_is_not_cell_filtered() {
    let vectors = vectors();
    let session = build_session(&vectors);
    let state = filter_for_viewer(&session.to_wire_state(), "alice", &session.definition);

    assert!(component_ids(grid(&state, "board")).contains("bob-unit-2"));
}
