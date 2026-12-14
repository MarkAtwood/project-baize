//! What GET /rooms/{id} tells a lobby.
//!
//! The handler itself lives in the binary and is reached end to end by
//! scripts/smoke-test.sh, which plays a game through a container and reads
//! this endpoint before, during and after. What is tested here is the part
//! that had a bug in it: which phase a room reports, and when.

use std::collections::{HashMap, HashSet};

use baize_engine::GameDefinition;
use baize_engine::GameSession;
use baize_engine::state::GameStatus;
use baize_server::room::{Room, RoomPhase, now_secs, phase_name};
use baize_server::vault::Vault;

fn definition_json() -> String {
    serde_json::json!({
        "game": { "name": "placeholder", "players": ["white", "black"], "information": "perfect" },
        "zones": { "board": { "zone_type": "grid", "visibility": "public", "dimensions": [3, 3] } },
        "components": {},
        "turn_order": { "type": "alternating", "players": ["white", "black"] },
        "phases": [],
        "rules": {},
        "end_conditions": [{ "result": "draw", "condition": "no_legal_moves" }],
        "authority": { "server_only": [], "client_verifiable": ["pass", "resign"] }
    })
    .to_string()
}

fn make_room() -> Room {
    let definition =
        GameDefinition::from_json(&definition_json()).expect("definition should parse");
    Room {
        id: "test".to_string(),
        session: GameSession::new(definition).expect("session should initialize"),
        vault: Vault::new(),
        players: HashMap::new(),
        max_players: 2,
        player_tokens: HashMap::new(),
        claim_deadline: None,
        ready_players: HashSet::new(),
        room_phase: RoomPhase::Waiting,
        created_at: now_secs(),
    }
}

#[test]
fn an_empty_room_is_waiting() {
    assert_eq!(phase_name(&make_room()), "waiting");
}

#[test]
fn a_full_and_willing_room_is_all_ready() {
    let mut room = make_room();
    room.room_phase = RoomPhase::AllReady;
    assert_eq!(phase_name(&room), "all_ready");
}

#[test]
fn a_started_room_is_in_progress() {
    let mut room = make_room();
    room.room_phase = RoomPhase::InProgress;
    assert_eq!(phase_name(&room), "in_progress");
}

#[test]
fn a_finished_game_reads_finished_however_the_room_phase_stands() {
    // The regression. room_phase tracks who is sitting down, and it returns
    // to Waiting when the players disconnect -- which is exactly what they do
    // when the game is over. A lobby reading room_phase alone therefore
    // offered finished tables as open ones.
    for phase in [
        RoomPhase::Waiting,
        RoomPhase::AllReady,
        RoomPhase::InProgress,
    ] {
        let mut room = make_room();
        room.room_phase = phase;
        room.session.runtime.status = GameStatus::Finished;
        assert_eq!(
            phase_name(&room),
            "finished",
            "a finished game should read finished"
        );
    }
}

#[test]
fn a_new_room_records_when_it_was_made() {
    let room = make_room();
    let now = now_secs();
    assert!(room.created_at > 0, "the epoch is not a plausible room age");
    assert!(
        room.created_at <= now && now - room.created_at < 60,
        "created_at {} is not near now {now}",
        room.created_at
    );
}
