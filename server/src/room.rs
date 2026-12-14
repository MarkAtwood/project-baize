#![allow(dead_code)]

use std::collections::{HashMap, HashSet};
use std::fmt;
use std::net::IpAddr;
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use tokio::sync::{Mutex, RwLock};

use baize_engine::GameDefinition;
use baize_engine::GameSession;

use crate::config;
use crate::store::Store;
use crate::vault::Vault;

/// Room phase: waiting for players, ready to start, or in progress.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RoomPhase {
    /// Players are joining and readying up.
    Waiting,
    /// All seats filled and all players ready; game can start.
    AllReady,
    /// Game is in progress (first action has been applied).
    InProgress,
}

/// A single game room: one game session with connected players.
///
/// **Security**: Debug output redacts the vault (hidden state) and
/// player tokens to prevent secret leakage through panic backtraces.
pub struct Room {
    pub id: String,
    pub session: GameSession,
    pub vault: Vault,
    /// Map of player seat name to connected sender.
    pub players: HashMap<String, PlayerConnection>,
    /// Maximum number of players allowed (from game definition).
    pub max_players: usize,
    /// Map of auth token to seat name for reconnection.
    pub player_tokens: HashMap<String, String>,
    /// Deadline for the current claim window (if active).
    /// When this instant passes, the connection loop auto-submits
    /// default claims for non-respondent players.
    pub claim_deadline: Option<tokio::time::Instant>,
    /// Players who have signaled ready. Cleared when a player disconnects.
    pub ready_players: HashSet<String>,
    /// Room phase: waiting for players, ready to start, or in progress.
    pub room_phase: RoomPhase,
    /// When the room was created, in seconds since the Unix epoch.
    ///
    /// A lobby sorts by it and shows how long a table has been waiting. It is
    /// wall-clock time and nothing in the engine reads it: a room restored
    /// from the store takes the time of its restore, because the store does
    /// not record the original and a wrong original would be worse than an
    /// honest new one.
    pub created_at: u64,
}

/// What phase to report a room as being in, for GET /rooms/{id}.
///
/// A finished game outranks the room's own phase, which tracks who is sitting
/// down rather than what has happened: `room_phase` returns to `Waiting` when
/// the players disconnect, so a won game read as waiting for players until
/// this was checked first. A lobby showing a finished table as open is an
/// invitation to join a game that is over.
pub fn phase_name(room: &Room) -> &'static str {
    if room.session.runtime.status == baize_engine::state::GameStatus::Finished {
        return "finished";
    }
    match room.room_phase {
        RoomPhase::Waiting => "waiting",
        RoomPhase::AllReady => "all_ready",
        RoomPhase::InProgress => "in_progress",
    }
}

/// Seconds since the Unix epoch, or 0 if the clock is before it.
pub fn now_secs() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

impl fmt::Debug for Room {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Room")
            .field("id", &self.id)
            .field("vault", &self.vault)
            .field(
                "players",
                &format_args!("<{} connected>", self.players.len()),
            )
            .field("max_players", &self.max_players)
            .field(
                "player_tokens",
                &format_args!("<{} tokens redacted>", self.player_tokens.len()),
            )
            .field("claim_deadline", &self.claim_deadline)
            .field("ready_players", &self.ready_players)
            .field("room_phase", &self.room_phase)
            .finish()
    }
}

/// Tracks a connected player's WebSocket sender.
pub struct PlayerConnection {
    pub seat: String,
    pub tx: tokio::sync::mpsc::Sender<String>,
}

/// Registry of all active rooms, with per-IP and global connection tracking.
pub struct RoomRegistry {
    rooms: RwLock<HashMap<String, Arc<Mutex<Room>>>>,
    /// Per-IP active connection count.
    ip_connections: RwLock<HashMap<IpAddr, Arc<AtomicUsize>>>,
    /// Total active connections across all IPs.
    total_connections: Arc<AtomicUsize>,
    /// Optional persistence layer.
    store: Option<Arc<dyn Store>>,
}

impl Default for RoomRegistry {
    fn default() -> Self {
        Self::new()
    }
}

impl RoomRegistry {
    pub fn new() -> Self {
        Self {
            rooms: RwLock::new(HashMap::new()),
            ip_connections: RwLock::new(HashMap::new()),
            total_connections: Arc::new(AtomicUsize::new(0)),
            store: None,
        }
    }

    pub fn with_store(store: Arc<dyn Store>) -> Self {
        Self {
            rooms: RwLock::new(HashMap::new()),
            ip_connections: RwLock::new(HashMap::new()),
            total_connections: Arc::new(AtomicUsize::new(0)),
            store: Some(store),
        }
    }

    /// Restore rooms from the persistence store. Call once at startup.
    pub async fn restore_from_store(&self) -> Result<usize, String> {
        let store = match &self.store {
            Some(s) => s,
            None => return Ok(0),
        };
        let room_ids = store.list_rooms().map_err(|e| e.to_string())?;
        let mut restored = 0;
        for room_id in &room_ids {
            match store.load_room(room_id) {
                Ok(Some(data)) => {
                    if let Err(e) = self
                        .create_room(room_id.clone(), &data.definition_json)
                        .await
                    {
                        eprintln!("[store] failed to restore room {room_id}: {e}");
                    } else {
                        restored += 1;
                    }
                }
                Ok(None) => {}
                Err(e) => {
                    eprintln!("[store] error loading room {room_id}: {e}");
                }
            }
        }
        Ok(restored)
    }

    /// Try to acquire a connection slot for the given IP.
    /// Returns Ok(guard) if under the limit, Err(message) if at capacity.
    ///
    /// Checks both per-IP and global connection limits.
    pub async fn acquire_ip_slot(&self, ip: IpAddr) -> Result<IpConnectionGuard, String> {
        // Check global connection limit first
        let total = self.total_connections.fetch_add(1, Ordering::SeqCst);
        if total >= config::MAX_TOTAL_CONNECTIONS {
            self.total_connections.fetch_sub(1, Ordering::SeqCst);
            return Err(format!(
                "server at connection capacity (max {max})",
                max = config::MAX_TOTAL_CONNECTIONS
            ));
        }

        let counter = {
            let mut map = self.ip_connections.write().await;
            // Lazy pruning: remove stale entries (counter == 0) to prevent
            // unbounded HashMap growth from unique IPs that have disconnected.
            map.retain(|_, c| c.load(Ordering::SeqCst) > 0);
            map.entry(ip)
                .or_insert_with(|| Arc::new(AtomicUsize::new(0)))
                .clone()
        };

        let current = counter.fetch_add(1, Ordering::SeqCst);
        if current >= config::MAX_CONNECTIONS_PER_IP {
            counter.fetch_sub(1, Ordering::SeqCst);
            self.total_connections.fetch_sub(1, Ordering::SeqCst);
            return Err(format!(
                "too many connections from {ip} (max {max})",
                max = config::MAX_CONNECTIONS_PER_IP
            ));
        }

        Ok(IpConnectionGuard {
            ip,
            counter,
            total_connections: self.total_connections.clone(),
            released: false,
        })
    }

    /// Return the current total connection count.
    pub fn total_connection_count(&self) -> usize {
        self.total_connections.load(Ordering::SeqCst)
    }

    /// Create a new room from a game definition JSON string.
    /// Returns the room ID.
    ///
    /// Preconditions:
    /// - room_id must not be empty
    /// - definition_json must not be empty
    pub async fn create_room(
        &self,
        room_id: String,
        definition_json: &str,
    ) -> Result<String, String> {
        debug_assert!(
            !room_id.is_empty(),
            "room: create_room room_id must not be empty"
        );
        debug_assert!(
            !definition_json.is_empty(),
            "room: create_room definition_json must not be empty"
        );
        {
            let rooms = self.rooms.read().await;
            if rooms.len() >= config::MAX_ROOMS {
                return Err(format!(
                    "server at room capacity (max {max})",
                    max = config::MAX_ROOMS
                ));
            }
        }

        let definition = GameDefinition::from_json(definition_json).map_err(|e| e.to_string())?;
        let max_players = match &definition.game.players {
            baize_engine::definition::Players::Named(names) => names.len(),
            baize_engine::definition::Players::Range { max, .. } => *max as usize,
        };
        let session = GameSession::new(definition).map_err(|e| e.to_string())?;
        let vault = Vault::new();

        debug_assert!(
            max_players > 0,
            "room: max_players must be > 0, got {max_players}"
        );

        let room = Room {
            id: room_id.clone(),
            session,
            vault,
            players: HashMap::new(),
            max_players,
            player_tokens: HashMap::new(),
            claim_deadline: None,
            ready_players: HashSet::new(),
            room_phase: RoomPhase::Waiting,
            created_at: now_secs(),
        };

        // Persist to store if available
        if let Some(ref store) = self.store {
            let state_json = serde_json::to_string(&room.session.to_wire_state())
                .expect("wire state should serialize to JSON");
            if let Err(e) = store.save_room(&room_id, definition_json, &state_json) {
                eprintln!("[store] failed to persist room {room_id}: {e}");
            }
        }

        let mut rooms = self.rooms.write().await;
        rooms.insert(room_id.clone(), Arc::new(Mutex::new(room)));

        // Postcondition: room must exist in the registry after insertion.
        debug_assert!(
            rooms.contains_key(&room_id),
            "room: postcondition failed — room '{}' not in registry after create",
            room_id
        );

        Ok(room_id)
    }

    /// Get an existing room by ID. Returns None if the room does not exist.
    pub async fn get_room(&self, room_id: &str) -> Option<Arc<Mutex<Room>>> {
        let rooms = self.rooms.read().await;
        rooms.get(room_id).cloned()
    }

    /// List all room IDs.
    pub async fn list_rooms(&self) -> Vec<String> {
        let rooms = self.rooms.read().await;
        rooms.keys().cloned().collect()
    }

    /// Persist state and events for a room after a mutation.
    pub fn persist_state(&self, room: &Room, event_lines: &[String]) {
        if let Some(ref store) = self.store {
            let state_json = serde_json::to_string(&room.session.to_wire_state())
                .expect("wire state should serialize to JSON");
            if let Err(e) = store.update_state(&room.id, &state_json) {
                eprintln!("[store] failed to update state for {}: {e}", room.id);
            }
            if !event_lines.is_empty() {
                if let Err(e) = store.append_events(&room.id, event_lines) {
                    eprintln!("[store] failed to append events for {}: {e}", room.id);
                }
            }
        }
    }

    /// Return the current number of rooms.
    pub async fn room_count(&self) -> usize {
        let rooms = self.rooms.read().await;
        rooms.len()
    }
}

/// RAII guard that decrements the per-IP and total connection counters on drop.
pub struct IpConnectionGuard {
    ip: IpAddr,
    counter: Arc<AtomicUsize>,
    total_connections: Arc<AtomicUsize>,
    released: bool,
}

impl std::fmt::Debug for IpConnectionGuard {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("IpConnectionGuard")
            .field("ip", &self.ip)
            .field("released", &self.released)
            .finish()
    }
}

impl IpConnectionGuard {
    /// Explicitly release the slot (also happens on drop).
    pub fn release(&mut self) {
        if !self.released {
            let prev = self.counter.fetch_sub(1, Ordering::SeqCst);
            debug_assert!(
                prev > 0,
                "room: IpConnectionGuard release underflow for {}",
                self.ip
            );
            let prev_total = self.total_connections.fetch_sub(1, Ordering::SeqCst);
            debug_assert!(
                prev_total > 0,
                "room: IpConnectionGuard total release underflow"
            );
            self.released = true;
        }
    }
}

impl Drop for IpConnectionGuard {
    fn drop(&mut self) {
        if !self.released {
            self.counter.fetch_sub(1, Ordering::SeqCst);
            self.total_connections.fetch_sub(1, Ordering::SeqCst);
            eprintln!("ip connection slot released for {}", self.ip);
        }
    }
}

/// Generate a random 128-bit hex token for player authentication.
pub fn generate_player_token() -> String {
    use rand::Rng;
    let mut rng = rand::rng();
    let a: u64 = rng.random();
    let b: u64 = rng.random();
    format!("{a:016x}{b:016x}")
}

/// Look up a seat by auth token. Returns None if token is unknown.
pub fn seat_for_token(room: &Room, token: &str) -> Option<String> {
    room.player_tokens.get(token).cloned()
}

/// Register a token for a seat. Returns the token.
///
/// Precondition: seat must not be empty.
pub fn register_token(room: &mut Room, seat: &str) -> String {
    debug_assert!(
        !seat.is_empty(),
        "room: seat name must not be empty for token registration"
    );
    let token = generate_player_token();
    room.player_tokens.insert(token.clone(), seat.to_string());
    token
}

/// Check if the room has capacity for another player.
pub fn room_has_capacity(room: &Room) -> bool {
    room.players.len() < room.max_players
}

/// Join a room as a player. Returns a bounded receiver for outbound messages.
/// The channel has MAX_OUTBOUND_QUEUE capacity; if a client falls behind,
/// the send will fail and the connection should be dropped.
///
/// Precondition: caller must verify room has capacity (via `room_has_capacity`)
/// before calling this for non-reconnection joins.
///
/// Postcondition: player count does not exceed max_players + reasonable spectator headroom.
pub fn join_room(room: &mut Room, seat: String) -> tokio::sync::mpsc::Receiver<String> {
    debug_assert!(!seat.is_empty(), "room: seat name must not be empty");

    let (tx, rx) = tokio::sync::mpsc::channel(config::MAX_OUTBOUND_QUEUE);
    room.players
        .insert(seat.clone(), PlayerConnection { seat, tx });

    // Postcondition: player count sanity check.
    // We allow max_players + spectators, but cap at a generous upper bound
    // to catch bugs where players are added without capacity checks.
    debug_assert!(
        room.players.len() <= room.max_players + config::MAX_CONNECTIONS_PER_IP,
        "room: postcondition failed — player count {} exceeds max_players {} + headroom {}",
        room.players.len(),
        room.max_players,
        config::MAX_CONNECTIONS_PER_IP
    );

    rx
}

/// Broadcast a JSON message to all connected players in a room.
/// Uses try_send to avoid blocking; if a player's queue is full,
/// the message is dropped and a warning is logged (the connection
/// handler will detect the closed channel and disconnect).
///
/// Precondition: message must not be empty (empty broadcasts are always bugs).
pub fn broadcast(room: &Room, message: &str) {
    debug_assert!(
        !message.is_empty(),
        "room: broadcast message must not be empty"
    );
    for conn in room.players.values() {
        if conn.tx.try_send(message.to_string()).is_err() {
            eprintln!(
                "[warning] outbound queue full for player '{}', message dropped",
                conn.seat
            );
        }
    }
}

/// Send a JSON message to a specific player.
///
/// Preconditions:
/// - seat must not be empty
/// - message must not be empty
pub fn send_to_player(room: &Room, seat: &str, message: &str) {
    debug_assert!(
        !seat.is_empty(),
        "room: send_to_player seat must not be empty"
    );
    debug_assert!(
        !message.is_empty(),
        "room: send_to_player message must not be empty"
    );
    if let Some(conn) = room.players.get(seat) {
        if conn.tx.try_send(message.to_string()).is_err() {
            eprintln!("[warning] outbound queue full for player '{seat}', message dropped");
        }
    }
}
