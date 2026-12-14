//! The server's randomness is committed to before play and revealed after it.
//!
//! docs/design.md decision 8: the server publishes a commitment to its randomness
//! seed before any player acts, derives every random value from that seed, and
//! reveals the seed when the game finishes. What these tests establish is that
//! the loop closes — a roll the protocol broadcast verifies against the seed
//! the protocol later revealed, and does not verify against anything else.
//!
//! The derivation itself, and its agreement with the Python engine, are tested
//! in `engine/tests/randomness_vectors.rs`.

use std::collections::HashMap;

use baize_engine::GameDefinition;
use baize_engine::GameSession;
use baize_engine::action::ServerMessage;
use baize_engine::commitment::verify_roll;
use baize_server::protocol::{HandleResult, handle_client_message};
use baize_server::room::{self, Room, RoomPhase};
use baize_server::vault::{self, Vault};

/// A two-seat game whose only randomness is dice.
fn dice_definition_json() -> String {
    serde_json::json!({
        "game": {
            "name": "placeholder",
            "players": ["white", "black"],
            "information": "perfect"
        },
        "zones": {
            "board": {
                "zone_type": "grid",
                "visibility": "public",
                "dimensions": [8, 8]
            }
        },
        "components": {},
        "turn_order": {"type": "alternating", "players": ["white", "black"]},
        "phases": [],
        "rules": {},
        "end_conditions": [{"result": "draw", "condition": "no_legal_moves"}],
        "authority": {
            "server_only": ["roll(board)"],
            "client_verifiable": ["move_piece", "place", "pass", "resign"],
            "classes": {"public_randomness": ["roll(board)"]}
        }
    })
    .to_string()
}

fn make_room(room_id: &str) -> Room {
    let definition =
        GameDefinition::from_json(&dice_definition_json()).expect("definition should parse");
    let session = GameSession::new(definition).expect("session should initialize");
    let mut room = Room {
        id: room_id.to_string(),
        session,
        vault: Vault::new(),
        players: HashMap::new(),
        max_players: 2,
        player_tokens: HashMap::new(),
        claim_deadline: None,
        ready_players: std::collections::HashSet::new(),
        room_phase: RoomPhase::InProgress,
        created_at: baize_server::room::now_secs(),
    };
    // Both seats connected, so a filtered broadcast has a seat to address.
    // The receivers are dropped here; the handlers under test return their
    // messages rather than sending them, and the seat names are what matter.
    drop(room::join_room(&mut room, "white".to_string()));
    drop(room::join_room(&mut room, "black".to_string()));
    room
}

fn roll(room: &mut Room, player: &str, dice: u32, dice_type: &str) -> ServerMessage {
    let msg = serde_json::json!({
        "message_type": "request_random",
        "game_id": room.id,
        "player": player,
        "random_request": {
            "random_type": "roll",
            "dice_count": dice,
            "dice_type": dice_type,
        }
    })
    .to_string();
    let mut seq = 0u64;
    match handle_client_message(room, player, &msg, &mut seq) {
        HandleResult::Broadcast(mut messages) => {
            assert_eq!(messages.len(), 1, "one result per request");
            messages.remove(0)
        }
        _ => panic!("request_random should broadcast one random result"),
    }
}

/// The commitment, draw, faces and results of a `RandomResult`: everything an
/// observer needs to check the roll once the seed is out.
fn roll_parts(msg: &ServerMessage) -> (String, u64, u32, Vec<u32>) {
    match msg {
        ServerMessage::RandomResult {
            random_value,
            commitment,
            draw,
            faces,
            ..
        } => (
            commitment.clone().expect("a roll carries the commitment"),
            draw.expect("a roll carries its draw number"),
            faces.expect("a roll carries its face count"),
            serde_json::from_value(random_value.clone()).expect("a roll is a list of faces"),
        ),
        _ => panic!("expected a random result"),
    }
}

/// A roll the protocol broadcast verifies against the seed it later reveals.
#[test]
fn a_published_roll_verifies_against_the_revealed_seed() {
    let mut room = make_room("rand_1");
    let result = roll(&mut room, "white", 2, "d6");
    let (commitment, draw, faces, values) = roll_parts(&result);

    assert_eq!(values.len(), 2, "two dice were asked for");
    assert_eq!(faces, 6, "the result says what was rolled");
    assert_eq!(commitment, room.vault.commitment(), "the room's commitment");

    let (seed, draws) = room.vault.reveal_once().expect("the first reveal answers");
    assert_eq!(draws, 1, "one draw was made");
    assert!(
        verify_roll(&commitment, &seed, draw, faces, &values),
        "the published roll must verify under the revealed seed"
    );
}

/// Every roll of a room gets its own draw number, so no roll can be
/// republished as another.
#[test]
fn each_roll_takes_the_next_draw() {
    let mut room = make_room("rand_2");

    let first = roll_parts(&roll(&mut room, "white", 1, "d6"));
    let second = roll_parts(&roll(&mut room, "white", 1, "d6"));

    assert_eq!(first.0, second.0, "one commitment for the room");
    assert_eq!((first.1, second.1), (0, 1), "consecutive draws");

    let (seed, draws) = room.vault.reveal_once().expect("the first reveal answers");
    assert_eq!(draws, 2);
    assert!(verify_roll(&first.0, &seed, first.1, first.2, &first.3));
    assert!(verify_roll(&second.0, &seed, second.1, second.2, &second.3));
    // The first roll does not verify as the second's draw, which is what the
    // draw number is for. With one d6 the two faces coincide 1 time in 6, so
    // the check allows for that rather than pretending it cannot happen.
    assert!(
        !verify_roll(&first.0, &seed, second.1, first.2, &first.3) || first.3 == second.3,
        "a roll must not verify as another draw's, unless the faces coincide"
    );
}

/// Resigning finishes the game, and the reveal rides out with the final
/// move so every player can check the rolls they saw.
#[test]
fn finishing_the_game_reveals_the_seed() {
    let mut room = make_room("rand_3");
    let result = roll(&mut room, "white", 2, "d6");
    let (commitment, draw, faces, values) = roll_parts(&result);

    let msg = serde_json::json!({
        "message_type": "submit_move",
        "game_id": "rand_3",
        "player": "white",
        "action": {"action_type": "resign"}
    })
    .to_string();
    let mut seq = 0u64;
    let handled = handle_client_message(&mut room, "white", &msg, &mut seq);

    let HandleResult::FilteredBroadcast { per_player } = handled else {
        panic!("resigning should produce a filtered broadcast");
    };
    assert_eq!(per_player.len(), 2, "both seats are told");

    for (seat, messages) in &per_player {
        let reveal = messages
            .iter()
            .find_map(|m| match m {
                ServerMessage::RandomnessReveal {
                    commitment,
                    seed,
                    draws,
                    ..
                } => Some((commitment.clone(), seed.clone(), *draws)),
                _ => None,
            })
            .unwrap_or_else(|| panic!("seat {seat} was not sent the reveal"));

        assert_eq!(
            reveal.0, commitment,
            "the reveal names the room's commitment"
        );
        assert_eq!(reveal.2, 1, "one draw was made");
        assert!(
            verify_roll(&reveal.0, &reveal.1, draw, faces, &values),
            "seat {seat} cannot check the roll it was shown"
        );
    }
}

/// The seed is published once. A second finished-game broadcast does not
/// repeat it, so nothing can mistake a later message for a second seed.
#[test]
fn the_seed_is_revealed_only_once() {
    let mut room = make_room("rand_4");
    assert!(room.vault.reveal_once().is_some(), "the first call answers");
    assert!(room.vault.reveal_once().is_none(), "the second does not");
}

/// Two rooms do not share a seed, so a roll of one cannot be passed off as a
/// roll of the other.
#[test]
fn rooms_commit_to_different_seeds() {
    let a = make_room("rand_5");
    let b = make_room("rand_6");
    assert_ne!(a.vault.commitment(), b.vault.commitment());
}

/// A shuffle consumes a draw; a draw from the top of an already-ordered deck
/// does not. Only the operations that consume randomness advance the counter.
#[test]
fn only_randomness_consuming_operations_take_a_draw() {
    let mut v = Vault::with_seed(11);
    assert_eq!(v.last_draw(), None, "nothing drawn yet");

    v.register_deck("deck", (0..5).map(|i| format!("c{i}")).collect());
    vault::draw_cards(&mut v, "deck", 1).expect("deck exists");
    assert_eq!(v.last_draw(), None, "a draw takes no randomness");

    vault::shuffle_zone(&mut v, "deck").expect("deck exists");
    assert_eq!(v.last_draw(), Some(0), "a shuffle does");

    vault::roll_dice(&mut v, 1, 6);
    assert_eq!(v.last_draw(), Some(1), "and so does a roll");
}

/// A shuffle of a zone that does not exist consumes no draw: a failed
/// operation must not shift every later draw number.
#[test]
fn a_failed_shuffle_takes_no_draw() {
    let mut v = Vault::with_seed(12);
    assert!(vault::shuffle_zone(&mut v, "absent").is_err());
    assert_eq!(v.last_draw(), None);
}
