//! Shared fixtures for the visibility vectors.
//!
//! Both `visibility.rs` and `test_vectors_visibility.rs` build the same state
//! from `tests/vectors/visibility.json`, so the builder lives here rather than
//! being copied into each. The filter itself is not here: it is
//! `baize_engine::visibility::filter_for_viewer`, the one the crate ships.
//!
//! A second copy of a filter or its fixture is how
//! `tests/test_visibility_rust.rs` drifted out of step and stayed that way,
//! so there is now one of each.

#![allow(dead_code)]

use baize_engine::definition::GameDefinition;
use baize_engine::runtime::*;
use baize_engine::state::*;
use indexmap::IndexMap;
use serde_json::Value;

pub fn load_vectors() -> Value {
    let raw = include_str!("../../../tests/vectors/visibility.json");
    serde_json::from_str(raw).expect("visibility.json must parse")
}

pub fn build_game_definition(vectors: &Value) -> GameDefinition {
    let def_value = vectors["game_definition"].clone();
    serde_json::from_value(def_value).expect("game_definition must parse into GameDefinition")
}

/// Build a GameSession and populate it with the components from `setup`.
pub fn build_session(vectors: &Value) -> GameSession {
    let def = build_game_definition(vectors);
    let mut session = GameSession::new(def).expect("session init");
    session.runtime.status = GameStatus::InProgress;

    let setup = &vectors["setup"];
    let components = setup["components"].as_array().expect("components array");

    for comp in components {
        let id_str = comp["id"].as_str().unwrap().to_string();
        let comp_type = comp["component_type"].as_str().unwrap().to_string();
        let zone_name = comp["zone"].as_str().unwrap().to_string();
        let owner = comp["owner"].as_str().map(|s| s.to_string());

        let mut properties = IndexMap::new();
        if let Some(props) = comp.get("properties").and_then(|p| p.as_object()) {
            for (k, v) in props {
                properties.insert(k.clone(), v.clone());
            }
        }

        let cid = session
            .runtime
            .components
            .insert(ComponentData {
                id: ComponentId(0),
                string_id: id_str,
                component_type: comp_type,
                owner: owner.clone(),
                facing: None,
                state: None,
                properties,
                span_cells: Vec::new(),
                orientation: None,
            })
            .unwrap();

        // Place into the correct zone.
        // Per-player zones live under player.zones; shared zones under session.runtime.zones.
        if let Some(ref owner_name) = owner {
            if let Some(player) = session.runtime.players.get_mut(owner_name) {
                if let Some(zone) = player.zones.get_mut(&zone_name) {
                    zone.set_add(cid);
                    continue;
                }
            }
        }
        // Shared zone
        if let Some(zone) = session.runtime.zones.get_mut(&zone_name) {
            match zone {
                RuntimeZone::OrderedStack { components } => components.push(cid),
                RuntimeZone::Set { components } => components.push(cid),
                _ => panic!("unexpected zone type for {zone_name}"),
            }
        } else {
            panic!("zone {zone_name} not found");
        }
    }

    session
}

/// Collect all component IDs from a wire zone state.
pub fn zone_component_ids(zone: &ZoneState) -> Vec<String> {
    match zone {
        ZoneState::OrderedStack { components, .. } | ZoneState::Set { components, .. } => {
            components.iter().map(|c| c.id.clone()).collect()
        }
        ZoneState::Grid { cells, .. } => {
            let mut ids = Vec::new();
            for contents in cells.values() {
                match contents {
                    CellContents::Single(c) => ids.push(c.id.clone()),
                    CellContents::Multiple(cs) => {
                        for c in cs {
                            ids.push(c.id.clone());
                        }
                    }
                    CellContents::Empty => {}
                }
            }
            ids
        }
        ZoneState::SingleSlot { component } => component.iter().map(|c| c.id.clone()).collect(),
        ZoneState::Counter { .. } => Vec::new(),
        ZoneState::Track { positions } => positions
            .values()
            .flat_map(|v| v.iter().map(|c| c.id.clone()))
            .collect(),
    }
}
