use std::collections::HashMap;

use baize_engine::action::{ClientMessage, RandomRequest, RandomType, ServerMessage};
use baize_engine::state::GameStatus;
use baize_engine::transition::{apply_action, apply_claim};
use baize_engine::visibility::filter_for_viewer_with_fog;

use crate::config;
use crate::room::{self, Room};
use crate::vault;

/// Structured error sent to the client for protocol violations.
fn error_response(game_id: &str, code: &str, detail: &str) -> String {
    serde_json::json!({
        "message_type": "error",
        "game_id": game_id,
        "error_code": code,
        "detail": detail,
    })
    .to_string()
}

/// Outcome of handling a client message.
pub enum HandleResult {
    /// Broadcast these server messages to all players (no state filtering).
    Broadcast(Vec<ServerMessage>),
    /// Send a reply only to the originating player (not broadcast).
    Reply(Vec<ServerMessage>),
    /// Send an error only to the originating player.
    Error(String),
    /// Send per-player filtered state after a move. Each player receives
    /// a MoveConfirmed with their own visibility-filtered result_state,
    /// followed by any message that is the same for everyone, such as the
    /// randomness reveal of a game that has just finished.
    FilteredBroadcast {
        per_player: HashMap<String, Vec<ServerMessage>>,
    },
}

/// Handle an incoming client message (JSON text) and return server responses.
///
/// Validates:
/// - JSON parse
/// - Player name matches the connection's assigned seat
/// - Sequence number is monotonically increasing (if present)
///
/// Preconditions:
/// - seat must not be empty (connection must have completed handshake and seat assignment)
/// - raw must not be empty (WebSocket text frames are never empty from axum)
/// - room.id must not be empty
///
/// `expected_seq` is the next expected sequence number for this connection.
/// Updated in-place on success.
pub fn handle_client_message(
    room: &mut Room,
    seat: &str,
    raw: &str,
    expected_seq: &mut u64,
) -> HandleResult {
    debug_assert!(
        !seat.is_empty(),
        "protocol: handle_client_message called with empty seat"
    );
    debug_assert!(
        !raw.is_empty(),
        "protocol: handle_client_message called with empty message"
    );
    debug_assert!(
        !room.id.is_empty(),
        "protocol: handle_client_message called on room with empty id"
    );

    let game_id = room.id.clone();

    // Parse JSON
    let msg: ClientMessage = match serde_json::from_str(raw) {
        Ok(m) => m,
        Err(e) => {
            eprintln!("[security] malformed JSON from seat '{seat}' in room '{game_id}': {e}");
            return HandleResult::Error(error_response(
                &game_id,
                "invalid_message",
                &format!("malformed JSON: {e}"),
            ));
        }
    };

    // Extract common fields for validation
    let (msg_player, msg_game_id, msg_seq) = match &msg {
        ClientMessage::SubmitMove {
            game_id,
            player,
            sequence,
            ..
        } => (player.as_str(), game_id.as_str(), *sequence),
        ClientMessage::RequestRandom {
            game_id, player, ..
        } => (player.as_str(), game_id.as_str(), None),
        ClientMessage::AcknowledgeState {
            game_id, player, ..
        } => (player.as_str(), game_id.as_str(), None),
        ClientMessage::SubmitClaim {
            game_id,
            player,
            sequence,
            ..
        } => (player.as_str(), game_id.as_str(), *sequence),
        ClientMessage::Ready {
            game_id, player, ..
        } => (player.as_str(), game_id.as_str(), None),
    };

    // Validate player name matches seat
    if msg_player != seat {
        eprintln!(
            "[security] seat mismatch in room '{game_id}': seat='{seat}', \
             claimed player='{msg_player}'"
        );
        return HandleResult::Error(error_response(
            &game_id,
            "seat_mismatch",
            &format!("you are seated as '{seat}' but claimed to be '{msg_player}'"),
        ));
    }

    // Validate game_id matches the room
    if msg_game_id != game_id {
        eprintln!(
            "[security] game_id mismatch from seat '{seat}': \
             room='{game_id}', message='{msg_game_id}'"
        );
        return HandleResult::Error(error_response(
            &game_id,
            "game_id_mismatch",
            &format!("this room is '{game_id}' but message targets '{msg_game_id}'"),
        ));
    }

    // Validate sequence number (if present): must be monotonically increasing
    if let Some(seq) = msg_seq {
        if seq < *expected_seq {
            eprintln!(
                "[security] replayed/out-of-order sequence from seat '{seat}' \
                 in room '{game_id}': got {seq}, expected >= {expected_seq}"
            );
            return HandleResult::Error(error_response(
                &game_id,
                "sequence_error",
                &format!("sequence {seq} is out of order (expected >= {expected_seq})"),
            ));
        }
        *expected_seq = seq + 1;
    }

    // Reject game-altering messages from spectators
    let is_spectator = seat.starts_with("spectator_");

    // Dispatch to handlers
    match msg {
        ClientMessage::SubmitMove { action, player, .. } => {
            if is_spectator {
                return HandleResult::Error(error_response(
                    &game_id,
                    "spectator_not_allowed",
                    "spectators cannot submit moves",
                ));
            }
            // Validate action fields against definition
            if let Err(e) = validate_action(&action, &room.session.definition) {
                eprintln!("[security] invalid action from seat '{seat}' in room '{game_id}': {e}");
                return HandleResult::Error(error_response(&game_id, "invalid_action", &e));
            }
            handle_submit_move(room, seat, &player, action)
        }

        ClientMessage::RequestRandom {
            random_request,
            player,
            ..
        } => {
            if is_spectator {
                return HandleResult::Error(error_response(
                    &game_id,
                    "spectator_not_allowed",
                    "spectators cannot request random values",
                ));
            }
            // Turn check: only the current player may request random values
            let current = room.session.current_player().unwrap_or("").to_string();
            if current != player {
                return HandleResult::Error(error_response(
                    &game_id,
                    "not_your_turn",
                    &format!("not your turn to request random (current: {current})"),
                ));
            }
            if let Err(e) = validate_random_request(&random_request, &room.session.definition) {
                eprintln!(
                    "[security] invalid random request from seat '{seat}' \
                     in room '{game_id}': {e}"
                );
                return HandleResult::Error(error_response(&game_id, "invalid_random_request", &e));
            }
            HandleResult::Broadcast(handle_request_random(room, seat, &player, random_request))
        }

        ClientMessage::AcknowledgeState {
            state_hash, player, ..
        } => {
            // BLAKE3 hex digest is exactly 64 chars
            if state_hash.len() != 64 || !state_hash.chars().all(|c| c.is_ascii_hexdigit()) {
                return HandleResult::Error(error_response(
                    &game_id,
                    "invalid_state_hash",
                    "state_hash must be a 64-character hex string",
                ));
            }
            // StateSync is sent only to the requesting player to prevent
            // leaking hidden/private zone contents to other players.
            HandleResult::Reply(handle_acknowledge_state(room, seat, &player, &state_hash))
        }

        ClientMessage::SubmitClaim { claim, player, .. } => {
            if is_spectator {
                return HandleResult::Error(error_response(
                    &game_id,
                    "spectator_not_allowed",
                    "spectators cannot submit claims",
                ));
            }
            // Validate claim string length
            if claim.is_empty() {
                return HandleResult::Error(error_response(
                    &game_id,
                    "invalid_claim",
                    "claim must not be empty",
                ));
            }
            if claim.len() > config::MAX_CLAIM_LENGTH {
                return HandleResult::Error(error_response(
                    &game_id,
                    "invalid_claim",
                    &format!(
                        "claim too long ({} chars, max {})",
                        claim.len(),
                        config::MAX_CLAIM_LENGTH
                    ),
                ));
            }
            handle_submit_claim(room, seat, &player, &claim)
        }

        ClientMessage::Ready { ready, player, .. } => {
            if is_spectator {
                return HandleResult::Error(error_response(
                    &game_id,
                    "spectator_not_allowed",
                    "spectators cannot signal ready",
                ));
            }
            handle_ready(room, seat, &player, ready)
        }
    }
}

/// Validate action fields for sanity and against the game definition.
fn validate_action(
    action: &baize_engine::action::Action,
    definition: &baize_engine::GameDefinition,
) -> Result<(), String> {
    // Validate string fields: non-empty and bounded length
    let string_fields: &[(&str, &Option<String>)] = &[
        ("component_id", &action.component_id),
        ("component_type", &action.component_type),
        ("zone", &action.zone),
        ("promote_to", &action.promote_to),
        ("swap_with", &action.swap_with),
        ("declaration", &action.declaration),
        ("dice_type", &action.dice_type),
    ];
    for (name, field) in string_fields {
        if let Some(v) = field {
            if v.is_empty() {
                return Err(format!("{name} must not be empty"));
            }
            if v.len() > config::MAX_ACTION_FIELD_LENGTH {
                return Err(format!(
                    "{name} too long ({} chars, max {})",
                    v.len(),
                    config::MAX_ACTION_FIELD_LENGTH
                ));
            }
        }
    }

    // rotation, if present, must be a valid value (0-359 degrees)
    if let Some(rot) = action.rotation {
        if rot >= 360 {
            return Err(format!("rotation {rot} out of range (0-359)"));
        }
    }

    // dice_count on an action must be bounded
    if let Some(dc) = action.dice_count {
        if dc > config::MAX_DICE_COUNT {
            return Err(format!(
                "dice_count {dc} exceeds maximum ({})",
                config::MAX_DICE_COUNT
            ));
        }
    }

    // Validate zone references against game definition
    if let Some(ref zone) = action.zone {
        if !definition.zones.contains_key(zone.as_str()) {
            return Err(format!("unknown zone: {zone}"));
        }
    }

    // Validate component_type against definition
    if let Some(ref ct) = action.component_type {
        if !definition.components.contains_key(ct.as_str()) {
            return Err(format!("unknown component type: {ct}"));
        }
    }

    // Validate promote_to target type exists
    if let Some(ref pt) = action.promote_to {
        if !definition.components.contains_key(pt.as_str()) {
            return Err(format!("unknown promote target type: {pt}"));
        }
    }

    Ok(())
}

/// Validate a random request for sanity and DoS prevention.
fn validate_random_request(
    request: &RandomRequest,
    definition: &baize_engine::GameDefinition,
) -> Result<(), String> {
    match request.random_type {
        RandomType::Roll => {
            if let Some(count) = request.dice_count {
                if count == 0 {
                    return Err("dice_count must be at least 1".to_string());
                }
                if count > config::MAX_DICE_COUNT {
                    return Err(format!(
                        "dice_count {count} exceeds maximum ({})",
                        config::MAX_DICE_COUNT
                    ));
                }
            }
            if let Some(ref dt) = request.dice_type {
                if dt.len() > 16 {
                    return Err("dice_type too long".to_string());
                }
                let faces: Option<u32> = dt.strip_prefix('d').and_then(|s| s.parse().ok());
                if let Some(f) = faces {
                    if f == 0 {
                        return Err("dice faces must be at least 1".to_string());
                    }
                    if f > config::MAX_DICE_FACES {
                        return Err(format!(
                            "dice faces {f} exceeds maximum ({})",
                            config::MAX_DICE_FACES
                        ));
                    }
                }
            }
        }
        RandomType::Draw => {
            if let Some(count) = request.draw_count {
                if count == 0 {
                    return Err("draw_count must be at least 1".to_string());
                }
                if count > config::MAX_DRAW_COUNT {
                    return Err(format!(
                        "draw_count {count} exceeds maximum ({})",
                        config::MAX_DRAW_COUNT
                    ));
                }
            }
            if let Some(ref zone) = request.draw_from {
                if zone.len() > config::MAX_ZONE_NAME_LENGTH {
                    return Err("draw_from zone name too long".to_string());
                }
                if !definition.zones.contains_key(zone.as_str()) {
                    return Err(format!("unknown draw_from zone: {zone}"));
                }
            }
        }
        RandomType::Shuffle => {
            if let Some(ref zone) = request.shuffle_zone {
                if zone.len() > config::MAX_ZONE_NAME_LENGTH {
                    return Err("shuffle_zone name too long".to_string());
                }
                if !definition.zones.contains_key(zone.as_str()) {
                    return Err(format!("unknown shuffle zone: {zone}"));
                }
            }
        }
    }
    Ok(())
}

/// Process a submit_move message:
/// 1. Verify it is this player's turn
/// 2. Apply the action through the engine
/// 3. Broadcast move_confirmed to all, or reply move_rejected to sender only
fn handle_submit_move(
    room: &mut Room,
    _seat: &str,
    player: &str,
    action: baize_engine::action::Action,
) -> HandleResult {
    let game_id = room.id.clone();

    // Check game is in progress or setup
    if room.session.runtime.status == GameStatus::Finished {
        return HandleResult::Reply(vec![ServerMessage::MoveRejected {
            game_id,
            action,
            reason: "game is finished".to_string(),
        }]);
    }

    // Enforce max moves per game to prevent indefinite resource consumption
    if room.session.runtime.sequence >= config::MAX_MOVES_PER_GAME {
        eprintln!(
            "[security] game in room '{game_id}' exceeded max move count ({})",
            config::MAX_MOVES_PER_GAME
        );
        return HandleResult::Reply(vec![ServerMessage::MoveRejected {
            game_id,
            action,
            reason: format!(
                "game exceeded maximum move count ({})",
                config::MAX_MOVES_PER_GAME
            ),
        }]);
    }

    // Enforce max events per game
    if room.session.runtime.event_count >= config::MAX_EVENTS_PER_GAME {
        eprintln!(
            "[security] game in room '{game_id}' exceeded max event count ({})",
            config::MAX_EVENTS_PER_GAME
        );
        return HandleResult::Reply(vec![ServerMessage::MoveRejected {
            game_id,
            action,
            reason: format!(
                "game exceeded maximum event count ({})",
                config::MAX_EVENTS_PER_GAME
            ),
        }]);
    }

    // Check it is this player's turn
    let current = room.session.current_player().unwrap_or("").to_string();
    if current != player {
        return HandleResult::Reply(vec![ServerMessage::MoveRejected {
            game_id,
            action,
            reason: format!("not your turn (current: {current})"),
        }]);
    }

    // Apply through the engine
    let seq_before = room.session.runtime.sequence;
    match apply_action(&mut room.session, &action) {
        Ok(_events) => {
            // Postcondition: sequence must advance after a successful action
            debug_assert!(
                room.session.runtime.sequence > seq_before,
                "protocol: postcondition failed — sequence did not advance after apply_action \
                 (before={seq_before}, after={})",
                room.session.runtime.sequence
            );
            let wire_state = room.session.to_wire_state();
            let sequence = wire_state.sequence;
            let definition = &room.session.definition;

            let mut per_player = HashMap::new();
            for seat_name in room.players.keys() {
                let filtered = filter_for_viewer_with_fog(
                    &wire_state,
                    seat_name,
                    definition,
                    Some(&room.session.runtime.zones),
                );
                let result_state = Some(
                    serde_json::to_value(&filtered)
                        .expect("filtered state should serialize to JSON"),
                );
                per_player.insert(
                    seat_name.clone(),
                    vec![ServerMessage::MoveConfirmed {
                        game_id: game_id.clone(),
                        sequence,
                        action: action.clone(),
                        result_state,
                    }],
                );
            }

            append_randomness_reveal(room, &mut per_player);
            HandleResult::FilteredBroadcast { per_player }
        }
        Err(e) => HandleResult::Reply(vec![ServerMessage::MoveRejected {
            game_id,
            action,
            reason: e.to_string(),
        }]),
    }
}

/// Process a submit_claim message:
/// 1. Verify a claim window is active
/// 2. Verify the player is eligible and has not already submitted
/// 3. Apply the claim through the engine
/// 4. If the window resolved (all claims in), clear the deadline and
///    broadcast the result state; otherwise broadcast only to the submitter
fn handle_submit_claim(room: &mut Room, _seat: &str, player: &str, claim: &str) -> HandleResult {
    let game_id = room.id.clone();

    // Check game is in progress
    if room.session.runtime.status == GameStatus::Finished {
        return HandleResult::Error(error_response(
            &game_id,
            "claim_rejected",
            "game is finished",
        ));
    }

    // Enforce max events per game
    if room.session.runtime.event_count >= config::MAX_EVENTS_PER_GAME {
        eprintln!(
            "[security] game in room '{game_id}' exceeded max event count ({})",
            config::MAX_EVENTS_PER_GAME
        );
        return HandleResult::Error(error_response(
            &game_id,
            "claim_rejected",
            &format!(
                "game exceeded maximum event count ({})",
                config::MAX_EVENTS_PER_GAME
            ),
        ));
    }

    // Server-side pre-checks (engine also validates, but we catch early
    // for better error messages and to avoid unnecessary engine calls)
    match &room.session.runtime.claim_window {
        None => {
            return HandleResult::Error(error_response(
                &game_id,
                "no_claim_window",
                "no active claim window",
            ));
        }
        Some(window) => {
            if !window.eligible_players.contains(&player.to_string()) {
                return HandleResult::Error(error_response(
                    &game_id,
                    "not_eligible",
                    &format!("player {player} is not eligible for this claim window"),
                ));
            }
            if window.submitted_claims.contains_key(player) {
                return HandleResult::Error(error_response(
                    &game_id,
                    "duplicate_claim",
                    &format!("player {player} has already submitted a claim"),
                ));
            }
        }
    }

    // Apply through the engine
    match apply_claim(&mut room.session, player, claim) {
        Ok(_events) => {
            // If the claim window was resolved (all claims in), clear the deadline
            if room.session.runtime.claim_window.is_none() {
                room.claim_deadline = None;
            }

            // Broadcast filtered state to all players (same as submit_move)
            let wire_state = room.session.to_wire_state();
            let sequence = wire_state.sequence;
            let definition = &room.session.definition;

            let mut per_player = HashMap::new();
            for seat_name in room.players.keys() {
                let filtered = filter_for_viewer_with_fog(
                    &wire_state,
                    seat_name,
                    definition,
                    Some(&room.session.runtime.zones),
                );
                let result_state = Some(
                    serde_json::to_value(&filtered)
                        .expect("filtered state should serialize to JSON"),
                );
                // Reuse MoveConfirmed with a synthetic action to signal
                // the claim result. The action_type is Declaration with
                // the claim in the declaration field.
                per_player.insert(
                    seat_name.clone(),
                    vec![ServerMessage::MoveConfirmed {
                        game_id: game_id.clone(),
                        sequence,
                        action: baize_engine::action::Action {
                            action_type: baize_engine::action::ActionType::DeclareAction,
                            authority: None,
                            component_id: None,
                            component_type: None,
                            from: None,
                            to: None,
                            zone: None,
                            count: None,
                            promote_to: None,
                            orientation: None,
                            rotation: None,
                            amount: None,
                            side: None,
                            swap_with: None,
                            dice_count: None,
                            dice_type: None,
                            declaration: Some(claim.to_string()),
                            commitment: None,
                            custom_data: None,
                            mental_poker_data: None,
                        },
                        result_state,
                    }],
                );
            }

            append_randomness_reveal(room, &mut per_player);
            HandleResult::FilteredBroadcast { per_player }
        }
        Err(e) => HandleResult::Error(error_response(&game_id, "claim_rejected", &e.to_string())),
    }
}

/// Append the randomness reveal to every player's messages, if the game has
/// just finished.
///
/// The server committed to its randomness seed in the welcome message, before
/// anyone acted; this publishes the seed so that every `RandomResult` of the
/// room can be checked against that commitment (docs/design.md decision 8). It
/// fires once: [`Vault::reveal_once`](crate::vault::Vault::reveal_once)
/// answers only the first caller.
///
/// ponytail: called from the move and claim paths, which are the two ways a
/// game reaches `Finished` through the engine. A room abandoned without
/// finishing never reveals, so a transcript of one cannot be checked. The
/// upgrade path is to reveal on room teardown as well, which needs a
/// broadcast from the connection layer rather than a handler result.
fn append_randomness_reveal(room: &mut Room, per_player: &mut HashMap<String, Vec<ServerMessage>>) {
    if room.session.runtime.status != GameStatus::Finished {
        return;
    }
    let commitment = room.vault.commitment();
    let Some((seed, draws)) = room.vault.reveal_once() else {
        return;
    };
    let reveal = ServerMessage::RandomnessReveal {
        game_id: room.id.clone(),
        commitment,
        seed,
        draws,
    };
    for messages in per_player.values_mut() {
        messages.push(reveal.clone());
    }
}

/// Process a request_random message:
/// Delegate to the vault for dice rolls, card draws, and shuffles.
///
/// Precondition: caller must have validated the random request via
/// `validate_random_request` before calling this function.
fn handle_request_random(
    room: &mut Room,
    _seat: &str,
    _player: &str,
    request: baize_engine::action::RandomRequest,
) -> Vec<ServerMessage> {
    let game_id = room.id.clone();

    match request.random_type {
        RandomType::Roll => {
            let dice_count = request.dice_count.unwrap_or(1);
            let dice_type = request.dice_type.as_deref().unwrap_or("d6");
            let faces: u32 = dice_type
                .strip_prefix('d')
                .and_then(|s| s.parse().ok())
                .unwrap_or(6);

            let results = vault::roll_dice(&mut room.vault, dice_count, faces);
            let random_value =
                serde_json::to_value(&results).expect("dice roll results should serialize to JSON");

            vec![ServerMessage::RandomResult {
                game_id,
                random_type: "roll".to_string(),
                random_value,
                commitment: Some(room.vault.commitment()),
                draw: room.vault.last_draw(),
                faces: Some(faces),
            }]
        }
        RandomType::Draw => {
            let draw_count = request.draw_count.unwrap_or(1);
            let zone = request.draw_from.as_deref().unwrap_or("deck");

            // Precondition: deck must exist before drawing
            if !room.vault.deck_exists(zone) {
                eprintln!(
                    "[guard] draw from non-existent deck zone '{zone}' \
                     in room '{game_id}'"
                );
                return vec![ServerMessage::RandomResult {
                    game_id,
                    random_type: "draw".to_string(),
                    random_value: serde_json::json!({
                        "error": format!("deck zone '{zone}' does not exist")
                    }),
                    commitment: Some(room.vault.commitment()),
                    draw: None,
                    faces: None,
                }];
            }

            let deck_size_before = room.vault.deck_size(zone);
            let drawn = vault::draw_cards(&mut room.vault, zone, draw_count)
                .expect("vault: draw_cards failed after deck_exists check");

            // Postcondition: drew at most what was available
            debug_assert!(
                drawn.len() <= deck_size_before,
                "protocol: postcondition failed — drew {} cards from deck with {deck_size_before}",
                drawn.len()
            );
            // Postcondition: drew at most what was requested
            debug_assert!(
                drawn.len() <= draw_count as usize,
                "protocol: postcondition failed — drew {} cards but only requested {draw_count}",
                drawn.len()
            );

            let random_value =
                serde_json::to_value(&drawn).expect("vault: drawn cards should serialize to JSON");

            // A draw takes cards off a deck the seed already ordered, so it
            // consumes no randomness of its own and carries no draw number.
            vec![ServerMessage::RandomResult {
                game_id,
                random_type: "draw".to_string(),
                random_value,
                commitment: Some(room.vault.commitment()),
                draw: None,
                faces: None,
            }]
        }
        RandomType::Shuffle => {
            let zone = request.shuffle_zone.as_deref().unwrap_or("deck");

            // Precondition: deck must exist before shuffling
            if !room.vault.deck_exists(zone) {
                eprintln!(
                    "[guard] shuffle of non-existent deck zone '{zone}' \
                     in room '{game_id}'"
                );
                return vec![ServerMessage::RandomResult {
                    game_id,
                    random_type: "shuffle".to_string(),
                    random_value: serde_json::json!({
                        "error": format!("deck zone '{zone}' does not exist")
                    }),
                    commitment: Some(room.vault.commitment()),
                    draw: None,
                    faces: None,
                }];
            }

            vault::shuffle_zone(&mut room.vault, zone)
                .expect("vault: shuffle_zone failed after deck_exists check");

            vec![ServerMessage::RandomResult {
                game_id,
                random_type: "shuffle".to_string(),
                random_value: serde_json::Value::Null,
                commitment: Some(room.vault.commitment()),
                draw: room.vault.last_draw(),
                faces: None,
            }]
        }
    }
}

/// Process an acknowledge_state message:
/// Compare the client's hash with the server's hash. If they diverge,
/// send a state_sync with the full authoritative state.
fn handle_acknowledge_state(
    room: &mut Room,
    seat: &str,
    _player: &str,
    client_hash: &str,
) -> Vec<ServerMessage> {
    let game_id = room.id.clone();
    let server_hash = room.session.compute_state_hash();

    if client_hash == server_hash {
        // Hashes match -- no response needed
        Vec::new()
    } else {
        // Desync detected -- send filtered state for this player
        eprintln!("state desync in room {game_id}: client={client_hash}, server={server_hash}");
        let wire_state = room.session.to_wire_state();
        let sequence = wire_state.sequence;
        let filtered = filter_for_viewer_with_fog(
            &wire_state,
            seat,
            &room.session.definition,
            Some(&room.session.runtime.zones),
        );
        let full_state =
            serde_json::to_value(&filtered).expect("filtered state should serialize to JSON");

        vec![ServerMessage::StateSync {
            game_id,
            sequence,
            full_state,
        }]
    }
}

/// Process a ready message:
/// 1. Toggle the player's ready status
/// 2. Build a ready_state snapshot for all defined seats
/// 3. If all seated players are ready, set AllReady; otherwise Waiting
/// 4. Broadcast the ready_state to all connected players
fn handle_ready(room: &mut Room, _seat: &str, player: &str, ready: bool) -> HandleResult {
    let game_id = room.id.clone();

    // Only toggle ready in Waiting or AllReady phases
    if room.room_phase == room::RoomPhase::InProgress {
        return HandleResult::Error(error_response(
            &game_id,
            "game_in_progress",
            "cannot change ready status after game has started",
        ));
    }

    if ready {
        room.ready_players.insert(player.to_string());
    } else {
        room.ready_players.remove(player);
    }

    // Build seats map for the broadcast
    let defined_players: Vec<String> = room.session.runtime.players.keys().cloned().collect();

    let mut seats = serde_json::Map::new();
    for p in &defined_players {
        let connected = room.players.contains_key(p);
        let is_ready = room.ready_players.contains(p);
        seats.insert(
            p.clone(),
            serde_json::json!({
                "connected": connected,
                "ready": is_ready,
            }),
        );
    }

    // Check if all defined (non-spectator) players are connected and ready
    let all_ready = defined_players
        .iter()
        .all(|p| room.players.contains_key(p) && room.ready_players.contains(p));

    if all_ready {
        room.room_phase = room::RoomPhase::AllReady;
    } else {
        room.room_phase = room::RoomPhase::Waiting;
    }

    let ready_msg = serde_json::json!({
        "message_type": "ready_state",
        "game_id": game_id,
        "seats": seats,
    })
    .to_string();

    // Broadcast to all connected players via room channels
    room::broadcast(room, &ready_msg);

    // Return empty broadcast (we already sent via room channels)
    HandleResult::Broadcast(Vec::new())
}
