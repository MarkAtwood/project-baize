//! Visibility model test runner for Baize (baize-562.4).
//!
//! Loads test vectors from tests/vectors/visibility.json, builds the game
//! state described therein, then applies visibility filtering for each viewer
//! and asserts the expected visible/hidden invariants.
//!
//! Run: cargo test --test visibility  (from the engine/ directory)

use baize_engine::definition::GameDefinition;
use baize_engine::runtime::*;
use baize_engine::state::*;
use baize_engine::visibility::filter_for_viewer;
use indexmap::IndexMap;
use serde_json::Value;
use std::collections::HashSet;

// ---------------------------------------------------------------------------
// Helpers: load the shared test fixture
// ---------------------------------------------------------------------------

fn load_vectors() -> Value {
    let raw = include_str!("../../tests/vectors/visibility.json");
    serde_json::from_str(raw).expect("visibility.json must parse")
}

fn build_game_definition(vectors: &Value) -> GameDefinition {
    let def_value = vectors["game_definition"].clone();
    serde_json::from_value(def_value).expect("game_definition must parse into GameDefinition")
}

/// Build a GameSession and populate it with the components from `setup`.
fn build_session(vectors: &Value) -> GameSession {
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
fn zone_component_ids(zone: &ZoneState) -> Vec<String> {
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

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

#[test]
fn public_zone_visible_to_all() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    // Both alice and bob see community cards
    for viewer in &["alice", "bob"] {
        let view = filter_for_viewer(&full_state, viewer, &def);
        let community = view.zones.get("community").expect("community zone");
        let ids: HashSet<String> = zone_component_ids(community).into_iter().collect();
        assert!(ids.contains("card-AH"), "{viewer} must see card-AH");
        assert!(ids.contains("card-KH"), "{viewer} must see card-KH");
        assert!(ids.contains("card-QS"), "{viewer} must see card-QS");
        assert_eq!(
            ids.len(),
            3,
            "{viewer} should see exactly 3 community cards"
        );
    }
}

#[test]
fn hidden_zone_invisible_to_players() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    for viewer in &["alice", "bob"] {
        let view = filter_for_viewer(&full_state, viewer, &def);

        // Deck: hidden zone — no component IDs visible
        let deck = view.zones.get("deck").expect("deck zone");
        let deck_ids = zone_component_ids(deck);
        assert!(
            deck_ids.is_empty(),
            "{viewer} must NOT see deck contents, found: {deck_ids:?}"
        );

        // Discard: also hidden
        let discard = view.zones.get("discard").expect("discard zone");
        let discard_ids = zone_component_ids(discard);
        assert!(
            discard_ids.is_empty(),
            "{viewer} must NOT see discard contents, found: {discard_ids:?}"
        );
    }
}

#[test]
fn hidden_zone_count_preserved() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    let view = filter_for_viewer(&full_state, "alice", &def);

    // Deck should report count=3 even though contents are hidden
    if let ZoneState::OrderedStack { count, .. } = view.zones.get("deck").unwrap() {
        assert_eq!(*count, Some(3), "deck count should be 3");
    } else {
        panic!("deck should be OrderedStack");
    }

    // Discard should report count=1
    if let ZoneState::Set { count, .. } = view.zones.get("discard").unwrap() {
        assert_eq!(*count, Some(1), "discard count should be 1");
    } else {
        panic!("discard should be Set");
    }
}

#[test]
fn private_zone_visible_to_owner() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    // Alice sees her own hand
    let alice_view = filter_for_viewer(&full_state, "alice", &def);
    let alice_hand = alice_view
        .players
        .get("alice")
        .and_then(|p| p.zones.get("hand"))
        .expect("alice should have hand zone");
    let alice_hand_ids: HashSet<String> = zone_component_ids(alice_hand).into_iter().collect();
    assert!(
        alice_hand_ids.contains("card-JD"),
        "alice must see her card-JD"
    );
    assert!(
        alice_hand_ids.contains("card-10S"),
        "alice must see her card-10S"
    );
    assert_eq!(alice_hand_ids.len(), 2, "alice should see exactly 2 cards");

    // Bob sees his own hand
    let bob_view = filter_for_viewer(&full_state, "bob", &def);
    let bob_hand = bob_view
        .players
        .get("bob")
        .and_then(|p| p.zones.get("hand"))
        .expect("bob should have hand zone");
    let bob_hand_ids: HashSet<String> = zone_component_ids(bob_hand).into_iter().collect();
    assert!(bob_hand_ids.contains("card-5C"), "bob must see his card-5C");
    assert!(bob_hand_ids.contains("card-9H"), "bob must see his card-9H");
    assert!(bob_hand_ids.contains("card-KD"), "bob must see his card-KD");
    assert_eq!(bob_hand_ids.len(), 3, "bob should see exactly 3 cards");
}

#[test]
fn private_zone_hidden_from_non_owner() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    // Alice must NOT see Bob's hand contents
    let alice_view = filter_for_viewer(&full_state, "alice", &def);
    let bob_hand_from_alice = alice_view
        .players
        .get("bob")
        .and_then(|p| p.zones.get("hand"))
        .expect("bob's hand zone should still exist in alice's view");
    let leaked_ids = zone_component_ids(bob_hand_from_alice);
    assert!(
        leaked_ids.is_empty(),
        "SECURITY: alice must NOT see bob's hand, but found: {leaked_ids:?}"
    );

    // Bob must NOT see Alice's hand contents
    let bob_view = filter_for_viewer(&full_state, "bob", &def);
    let alice_hand_from_bob = bob_view
        .players
        .get("alice")
        .and_then(|p| p.zones.get("hand"))
        .expect("alice's hand zone should still exist in bob's view");
    let leaked_ids = zone_component_ids(alice_hand_from_bob);
    assert!(
        leaked_ids.is_empty(),
        "SECURITY: bob must NOT see alice's hand, but found: {leaked_ids:?}"
    );
}

#[test]
fn private_zone_count_visible_to_non_owner() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    // Alice can see that bob has 3 cards (count), even if she can't see them
    let alice_view = filter_for_viewer(&full_state, "alice", &def);
    let bob_hand_from_alice = alice_view
        .players
        .get("bob")
        .and_then(|p| p.zones.get("hand"))
        .expect("bob's hand zone");

    if let ZoneState::Set { count, .. } = bob_hand_from_alice {
        assert_eq!(*count, Some(3), "alice should see bob has 3 cards");
    } else {
        panic!("bob's hand should be a Set");
    }

    // Bob can see that alice has 2 cards
    let bob_view = filter_for_viewer(&full_state, "bob", &def);
    let alice_hand_from_bob = bob_view
        .players
        .get("alice")
        .and_then(|p| p.zones.get("hand"))
        .expect("alice's hand zone");

    if let ZoneState::Set { count, .. } = alice_hand_from_bob {
        assert_eq!(*count, Some(2), "bob should see alice has 2 cards");
    } else {
        panic!("alice's hand should be a Set");
    }
}

#[test]
fn server_sees_everything() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    let server_view = filter_for_viewer(&full_state, "__server__", &def);

    // Server sees deck
    let deck = server_view.zones.get("deck").expect("deck zone");
    let deck_ids: HashSet<String> = zone_component_ids(deck).into_iter().collect();
    assert_eq!(deck_ids.len(), 3, "server sees all 3 deck cards");
    assert!(deck_ids.contains("card-2D"));
    assert!(deck_ids.contains("card-3D"));
    assert!(deck_ids.contains("card-4C"));

    // Server sees discard
    let discard = server_view.zones.get("discard").expect("discard zone");
    let discard_ids = zone_component_ids(discard);
    assert_eq!(discard_ids.len(), 1);
    assert_eq!(discard_ids[0], "card-7H");

    // Server sees community
    let community = server_view.zones.get("community").expect("community zone");
    let comm_ids: HashSet<String> = zone_component_ids(community).into_iter().collect();
    assert_eq!(comm_ids.len(), 3);

    // Server sees both hands
    let alice_hand = server_view
        .players
        .get("alice")
        .and_then(|p| p.zones.get("hand"))
        .expect("alice hand");
    let alice_ids: HashSet<String> = zone_component_ids(alice_hand).into_iter().collect();
    assert_eq!(alice_ids.len(), 2);
    assert!(alice_ids.contains("card-JD"));
    assert!(alice_ids.contains("card-10S"));

    let bob_hand = server_view
        .players
        .get("bob")
        .and_then(|p| p.zones.get("hand"))
        .expect("bob hand");
    let bob_ids: HashSet<String> = zone_component_ids(bob_hand).into_iter().collect();
    assert_eq!(bob_ids.len(), 3);
    assert!(bob_ids.contains("card-5C"));
    assert!(bob_ids.contains("card-9H"));
    assert!(bob_ids.contains("card-KD"));
}

#[test]
fn public_counter_visible_to_all() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    // Public per-player counters (score) should be visible to both players
    for viewer in &["alice", "bob"] {
        let view = filter_for_viewer(&full_state, viewer, &def);

        for player_name in &["alice", "bob"] {
            let score_zone = view
                .players
                .get(*player_name)
                .and_then(|p| p.zones.get("score"))
                .unwrap_or_else(|| panic!("{player_name}'s score zone"));

            // A public counter keeps its value. Checking only the variant
            // would pass against a counter whose value had been stripped.
            let ZoneState::Counter { value } = score_zone else {
                panic!("{player_name}'s score should be a Counter zone");
            };
            assert!(
                value.is_some(),
                "{player_name}'s public score must keep its value for {viewer}",
            );
        }
    }
}

#[test]
fn filtered_view_never_leaks_hidden_component_properties() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    let alice_view = filter_for_viewer(&full_state, "alice", &def);

    // Serialize alice's view to JSON and search for hidden component IDs
    let json = serde_json::to_string(&alice_view).unwrap();

    // These are in the deck (hidden zone) — must not appear anywhere in alice's view
    assert!(
        !json.contains("card-2D"),
        "SECURITY: card-2D (hidden deck) leaked into alice's view"
    );
    assert!(
        !json.contains("card-3D"),
        "SECURITY: card-3D (hidden deck) leaked into alice's view"
    );
    assert!(
        !json.contains("card-4C"),
        "SECURITY: card-4C (hidden deck) leaked into alice's view"
    );
    assert!(
        !json.contains("card-7H"),
        "SECURITY: card-7H (hidden discard) leaked into alice's view"
    );

    // Bob's hand cards must not appear in alice's view
    assert!(
        !json.contains("card-5C"),
        "SECURITY: card-5C (bob's hand) leaked into alice's view"
    );
    assert!(
        !json.contains("card-9H"),
        "SECURITY: card-9H (bob's hand) leaked into alice's view"
    );
    assert!(
        !json.contains("card-KD"),
        "SECURITY: card-KD (bob's hand) leaked into alice's view"
    );

    // Alice's own cards and public cards SHOULD appear
    assert!(json.contains("card-JD"), "alice should see her own card-JD");
    assert!(
        json.contains("card-10S"),
        "alice should see her own card-10S"
    );
    assert!(json.contains("card-AH"), "alice should see public card-AH");
}

#[test]
fn inverted_private_zone_is_hidden_from_its_owner() {
    // A zone private to "others" is the one zone its owner may not read.
    // Indian Poker is this with one card, Hanabi with five, and no other
    // visibility in the model can express it: "hidden" would keep it from
    // everyone and "owner" would show it to exactly the wrong player.
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    let alice_view = filter_for_viewer(&full_state, "alice", &def);

    let own = alice_view
        .players
        .get("alice")
        .and_then(|p| p.zones.get("forehead"))
        .expect("alice should have a forehead zone");
    let own_ids: HashSet<String> = zone_component_ids(own).into_iter().collect();
    assert!(
        !own_ids.contains("card-7D"),
        "alice must not read the card on her own forehead"
    );
    if let ZoneState::Set { count, .. } = own {
        assert_eq!(
            *count,
            Some(1),
            "the count stays: alice knows a card is there"
        );
    }

    let other = alice_view
        .players
        .get("bob")
        .and_then(|p| p.zones.get("forehead"))
        .expect("bob should have a forehead zone");
    let other_ids: HashSet<String> = zone_component_ids(other).into_iter().collect();
    assert!(
        other_ids.contains("card-8D"),
        "alice must read the card on bob's forehead"
    );
}

#[test]
fn a_shared_zone_private_to_a_seat_is_read_by_that_seat_alone() {
    // Mastermind's codemaker knows the code they set, and Scotland Yard's
    // Mr X knows where Mr X is. Both are shared zones naming one seat, and
    // before the role was resolved they were kept from every player,
    // including the one player whose secret it is.
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let full_state = session.to_wire_state();

    let alice_view = filter_for_viewer(&full_state, "alice", &def);
    let code = alice_view
        .zones
        .get("secret_code")
        .expect("secret_code zone");
    let code_ids: HashSet<String> = zone_component_ids(code).into_iter().collect();
    assert!(
        code_ids.contains("card-AC"),
        "the seat the zone names must read it"
    );

    let bob_view = filter_for_viewer(&full_state, "bob", &def);
    let code = bob_view.zones.get("secret_code").expect("secret_code zone");
    let code_ids: HashSet<String> = zone_component_ids(code).into_iter().collect();
    assert!(
        code_ids.is_empty(),
        "every other seat reads the count and no contents"
    );
    if let ZoneState::Set { count, .. } = code {
        assert_eq!(*count, Some(1), "the count stays");
    }
}

#[test]
fn a_private_role_naming_no_seat_is_readable_by_nobody() {
    // The catalogue also declares zones private to an audience the game's
    // own hidden state picks out: {private: spies} in The Resistance,
    // {private: werewolves}, {private: holder} in Mafia de Cuba. This model
    // cannot resolve those without knowing the secret, so it keeps them
    // from every player rather than guessing. A typo in a role name lands
    // here too, which is the safe direction for a typo to fail.
    let vectors = load_vectors();
    let mut def_value = vectors["game_definition"].clone();
    def_value["zones"]["secret_code"]["visibility"] = serde_json::json!({ "private": "spies" });
    let mut patched = vectors.clone();
    patched["game_definition"] = def_value;

    let session = build_session(&patched);
    let def = build_game_definition(&patched);
    let full_state = session.to_wire_state();

    for viewer in ["alice", "bob"] {
        let view = filter_for_viewer(&full_state, viewer, &def);
        let code = view.zones.get("secret_code").expect("secret_code zone");
        assert!(
            zone_component_ids(code).is_empty(),
            "{viewer} must not read a zone whose audience this model cannot resolve"
        );
    }
}

#[test]
fn a_face_down_component_in_a_public_zone_is_still_visible() {
    // Deliberate, and the reason Stratego's ranks and Mahjong's concealed
    // kan had to become private zones rather than face-down components:
    // redaction works per zone and never reads a component's facing. A
    // reader who assumes otherwise writes a definition that leaks, so the
    // assumption is pinned here rather than left to be discovered.
    let vectors = load_vectors();
    let mut session = build_session(&vectors);
    let def = build_game_definition(&vectors);

    // Turn a card in the public community zone face down.
    let cid = session
        .runtime
        .components
        .iter()
        .find(|c| c.string_id == "card-AH")
        .map(|c| c.id)
        .expect("card-AH exists");
    session
        .runtime
        .components
        .get_mut(cid)
        .expect("card-AH")
        .facing = Some(Facing::FaceDown);

    let full_state = session.to_wire_state();
    for viewer in ["alice", "bob"] {
        let view = filter_for_viewer(&full_state, viewer, &def);
        let community = view.zones.get("community").expect("community zone");
        assert!(
            zone_component_ids(community).contains(&"card-AH".to_string()),
            "{viewer} sees a face-down card in a public zone: facing is \
             display and rule state, not secrecy"
        );
    }
}

#[test]
fn draw_visibility_does_not_change_how_a_zone_is_filtered() {
    // draw_visibility describes what items become once drawn out, which the
    // zone they are drawn into already governs. It is advisory, so a hidden
    // zone that declares a public draw stays hidden in full: the next item
    // is not exposed. Carcassonne and Scrabble depend on that -- neither
    // deck may show its next tile -- and Skip-Bo, whose top stock card is
    // genuinely visible, needs a zone of its own for that one card.
    let vectors = load_vectors();
    let mut patched = vectors.clone();
    patched["game_definition"]["zones"]["deck"]["draw_visibility"] = serde_json::json!("public");

    let session = build_session(&patched);
    let def = build_game_definition(&patched);
    let full_state = session.to_wire_state();

    let view = filter_for_viewer(&full_state, "alice", &def);
    let deck = view.zones.get("deck").expect("deck zone");
    assert!(
        zone_component_ids(deck).is_empty(),
        "a hidden zone declaring a public draw still hides every item"
    );
    if let ZoneState::OrderedStack { count, .. } = deck {
        assert_eq!(*count, Some(3), "the count stays");
    }
}

/// A counter's value is the whole of its contents, so a private counter that
/// publishes its value is not private at all.
///
/// This is the shape the catalogue's three hidden quantities take: Power
/// Grid's Elektro, Modern Art's money and Mafia de Cuba's stash are each a
/// `counter` zone declared `{private: owner}`, and for each the number *is*
/// the secret. Redaction used to clone the value through unchanged, so every
/// opponent read it.
#[test]
fn a_private_counter_hides_its_value_from_everyone_else() {
    let vectors = load_vectors();
    let mut session = build_session(&vectors);
    let def = build_game_definition(&vectors);

    // Give the two purses different non-zero values, so that a redacted
    // counter cannot be mistaken for one that merely holds zero.
    for (name, amount) in [("alice", 17_i64), ("bob", 42_i64)] {
        let player = session
            .runtime
            .players
            .get_mut(name)
            .unwrap_or_else(|| panic!("player {name}"));
        match player.zones.get_mut("purse") {
            Some(RuntimeZone::Counter { value }) => *value = amount,
            other => panic!("{name}'s purse should be a counter, got {other:?}"),
        }
    }

    let full_state = session.to_wire_state();

    for viewer in &["alice", "bob"] {
        let view = filter_for_viewer(&full_state, viewer, &def);
        for (owner, amount) in [("alice", 17_i64), ("bob", 42_i64)] {
            let purse = view
                .players
                .get(owner)
                .and_then(|p| p.zones.get("purse"))
                .unwrap_or_else(|| panic!("{owner}'s purse"));
            let ZoneState::Counter { value } = purse else {
                panic!("{owner}'s purse should stay a Counter zone");
            };
            if owner == *viewer {
                assert_eq!(
                    value.as_ref().and_then(|n| n.as_i64()),
                    Some(amount),
                    "{owner} must still read their own purse",
                );
            } else {
                assert!(
                    value.is_none(),
                    "{viewer} must not read {owner}'s purse, got {value:?}",
                );
            }
        }
    }
}

/// The zone stays in the view when its value is redacted: a viewer learns
/// that the counter exists, which is public, and not what it holds.
#[test]
fn a_redacted_counter_is_still_present_in_the_view() {
    let vectors = load_vectors();
    let session = build_session(&vectors);
    let def = build_game_definition(&vectors);
    let view = filter_for_viewer(&session.to_wire_state(), "alice", &def);

    assert!(
        view.players
            .get("bob")
            .is_some_and(|p| p.zones.contains_key("purse")),
        "bob's purse should be listed for alice, with no value",
    );
}
