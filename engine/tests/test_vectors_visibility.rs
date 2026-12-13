//! Run the shared visibility vectors against the Rust engine.
//!
//! `tests/vectors/visibility.json` carries a `test_cases` array written as
//! the contract between the Rust and Python filters, which until now neither
//! harness executed: both sides had hand-written tests and the vectors were
//! documentation nobody ran. That is how the stale copy of this filter in
//! `tests/test_visibility_rust.rs` drifted without anyone noticing.
//!
//! The Python counterpart is `tests/test_vectors_visibility.py` and reads the
//! same cases, so a disagreement between the engines fails both.

use std::collections::HashMap;

use baize_engine::state::{GameState, ZoneState};
use baize_engine::visibility::filter_for_viewer;
use serde_json::Value;

mod common;
use common::{build_game_definition, build_session, load_vectors, zone_component_ids};

/// The marker a case uses in place of a component list for a counter zone,
/// whose contents are a number rather than components.
const COUNTER: &str = "counter";

/// Component ids a zone exposes, or the counter marker when it keeps a value.
///
/// A counter holds a number rather than components, so the vectors mark a
/// readable counter with the string "counter" and a redacted one with
/// nothing, which is what a dropped value looks like on the wire.
fn zone_ids(zone: Option<&ZoneState>) -> Vec<String> {
    match zone {
        None => Vec::new(),
        Some(ZoneState::Counter { value }) => {
            if value.is_some() {
                vec![COUNTER.to_string()]
            } else {
                Vec::new()
            }
        }
        Some(other) => zone_component_ids(other),
    }
}

fn zone_count(zone: Option<&ZoneState>) -> Option<u32> {
    match zone? {
        ZoneState::OrderedStack { count, .. } | ZoneState::Set { count, .. } => *count,
        _ => None,
    }
}

/// Expected ids for a case entry, which is a list or the counter marker.
fn wanted(expected: &Value) -> Vec<String> {
    if expected.as_str() == Some(COUNTER) {
        return vec![COUNTER.to_string()];
    }
    expected
        .as_array()
        .map(|a| {
            a.iter()
                .filter_map(|v| v.as_str().map(str::to_string))
                .collect()
        })
        .unwrap_or_default()
}

fn shared_zones(block: &Value) -> HashMap<String, Value> {
    block["zones"]
        .as_object()
        .map(|o| o.iter().map(|(k, v)| (k.clone(), v.clone())).collect())
        .unwrap_or_default()
}

fn check_case(case: &Value, view: &GameState, name: &str) {
    let viewer = case["viewer"].as_str().unwrap();
    let visible = &case["expected_visible"];
    let hidden = &case["expected_hidden"];

    for (zone, expected) in shared_zones(visible) {
        let got = zone_ids(view.zones.get(&zone));
        for id in wanted(&expected) {
            assert!(
                got.contains(&id),
                "{name}: {viewer} should read {id} in {zone}, got {got:?}",
            );
        }
    }
    for (zone, expected) in shared_zones(hidden) {
        let got = zone_ids(view.zones.get(&zone));
        for id in wanted(&expected) {
            assert!(
                !got.contains(&id),
                "{name}: {viewer} must not read {id} in {zone}",
            );
        }
    }

    for (block, want_present) in [(visible, true), (hidden, false)] {
        let Some(players) = block["player_zones"].as_object() else {
            continue;
        };
        for (player, zones) in players {
            for (zone, expected) in zones.as_object().expect("zone map") {
                let got = zone_ids(
                    view.players
                        .get(player)
                        .and_then(|p| p.zones.get(zone.as_str())),
                );
                for id in wanted(expected) {
                    assert_eq!(
                        got.contains(&id),
                        want_present,
                        "{name}: {viewer} reading {id} in {player}.{zone} \
                         should be {want_present}, got {got:?}",
                    );
                }
            }
        }
    }

    if let Some(counts) = visible["zone_counts"].as_object() {
        for (zone, expected) in counts {
            assert_eq!(
                zone_count(view.zones.get(zone.as_str())),
                expected.as_u64().map(|n| n as u32),
                "{name}: {zone} count for {viewer}",
            );
        }
    }
    if let Some(players) = visible["player_zone_counts"].as_object() {
        for (player, zones) in players {
            for (zone, expected) in zones.as_object().expect("count map") {
                assert_eq!(
                    zone_count(
                        view.players
                            .get(player)
                            .and_then(|p| p.zones.get(zone.as_str()))
                    ),
                    expected.as_u64().map(|n| n as u32),
                    "{name}: {player}.{zone} count for {viewer}",
                );
            }
        }
    }
}

#[test]
fn every_shared_vector_case_holds() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    let cases = vectors["test_cases"].as_array().expect("test_cases");
    assert!(
        cases.len() >= 17,
        "the vectors were unexecuted long enough for a copy of the filter to \
         drift unnoticed; adding a case without running it should fail",
    );

    for case in cases {
        let name = case["name"].as_str().expect("case name");
        let viewer = case["viewer"].as_str().expect("case viewer");
        let view = filter_for_viewer(&full_state, viewer, &def);
        check_case(case, &view, name);
    }
}
