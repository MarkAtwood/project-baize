use serde::{Deserialize, Serialize};

// --- Handshake ---

/// Protocol version. Increment on breaking changes.
pub const PROTOCOL_VERSION: u32 = 1;

/// First message a client must send after WebSocket connect.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Hello {
    pub protocol_version: u32,
    #[serde(default = "default_client_type")]
    pub client_type: ClientType,
    #[serde(default)]
    pub capabilities: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub token: Option<String>,
    /// Preferred seat name. If provided, the server will assign this seat
    /// instead of auto-picking. Rejected if the seat doesn't exist or is taken.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub preferred_seat: Option<String>,
}

fn default_client_type() -> ClientType {
    ClientType::Browser
}

/// Server response to a valid Hello.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Welcome {
    pub protocol_version: u32,
    pub server_version: String,
    pub seat: String,
    pub game_id: String,
    pub token: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ClientType {
    Browser,
    Mobile,
    Desktop,
    Bot,
    Test,
}

// --- Client messages ---

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "message_type", rename_all = "snake_case")]
#[allow(clippy::large_enum_variant)]
pub enum ClientMessage {
    SubmitMove {
        game_id: String,
        player: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        sequence: Option<u64>,
        action: Action,
    },
    RequestRandom {
        game_id: String,
        player: String,
        random_request: RandomRequest,
    },
    AcknowledgeState {
        game_id: String,
        player: String,
        state_hash: String,
    },
    SubmitClaim {
        game_id: String,
        player: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        sequence: Option<u64>,
        claim: String,
    },
    /// Signal ready (or un-ready) to start the game.
    Ready {
        game_id: String,
        player: String,
        ready: bool,
    },
}

// --- Server messages ---

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "message_type", rename_all = "snake_case")]
pub enum ServerMessage {
    MoveConfirmed {
        game_id: String,
        sequence: u64,
        action: Action,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        result_state: Option<serde_json::Value>,
    },
    MoveRejected {
        game_id: String,
        action: Action,
        reason: String,
    },
    RandomResult {
        game_id: String,
        random_type: String,
        random_value: serde_json::Value,
        /// The room's randomness commitment, repeated so that each result
        /// stands on its own in a transcript. See
        /// [`crate::commitment::seed_commitment`].
        #[serde(default, skip_serializing_if = "Option::is_none")]
        commitment: Option<String>,
        /// Which draw of the room's randomness this was. A client checks a
        /// roll by recomputing it from this and the revealed seed; absent on
        /// a result that consumed no randomness, such as a rejected request.
        #[serde(default, skip_serializing_if = "Option::is_none")]
        draw: Option<u64>,
        /// How many faces each die of a roll had.
        ///
        /// The result is broadcast but the request is not, so without this a
        /// roll could only be checked by the player who asked for it. That
        /// would leave a server free to roll again for everyone else, which
        /// is the thing the commitment is here to stop. Absent on anything
        /// that is not a roll.
        #[serde(default, skip_serializing_if = "Option::is_none")]
        faces: Option<u32>,
    },
    /// The seed behind every `RandomResult` of this room, published once the
    /// game is finished so that the results can be checked against the
    /// commitment. See [`crate::commitment`] for the derivation.
    RandomnessReveal {
        game_id: String,
        commitment: String,
        seed: String,
        /// How many draws the room made. A verifier that has fewer results
        /// than this knows it is missing some.
        draws: u64,
    },
    Reveal {
        game_id: String,
        reveal_to: String,
        facts: Vec<Fact>,
    },
    StateSync {
        game_id: String,
        sequence: u64,
        full_state: serde_json::Value,
    },
}

// --- Actions ---

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Action {
    pub action_type: ActionType,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub authority: Option<AuthorityTag>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub component_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub component_type: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub from: Option<Position>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub to: Option<Position>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub zone: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub count: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub promote_to: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub orientation: Option<Orientation>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub rotation: Option<u16>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub amount: Option<serde_json::Number>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub side: Option<crate::definition::CastleSide>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dice_count: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dice_type: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub swap_with: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub declaration: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub commitment: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub custom_data: Option<serde_json::Value>,
    /// Serialized mental poker data (shuffle deck, decryption share, or key reveal).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mental_poker_data: Option<serde_json::Value>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ActionType {
    MovePiece,
    Place,
    Draw,
    PlayCard,
    Discard,
    RollDice,
    Flip,
    Promote,
    Swap,
    Remove,
    Pass,
    Resign,
    OfferDraw,
    AcceptDraw,
    DeclineDraw,
    Fold,
    Check,
    Call,
    Raise,
    AllIn,
    PlaceShip,
    Fire,
    Castle,
    EnPassant,
    Commit,
    Reveal,
    DeclareAction,
    Custom,
    ClaimAction,
    /// Submit encrypted+shuffled deck during mental poker shuffle phase.
    ShuffleDeck,
    /// Submit decryption share for dealing a card to another player.
    DecryptionShare,
    /// Reveal encryption key at showdown for verification.
    KeyReveal,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AuthorityTag {
    ClientVerifiable,
    ServerOnly,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Orientation {
    Horizontal,
    Vertical,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Position {
    Coordinate(String),
    Structured {
        #[serde(default, skip_serializing_if = "Option::is_none")]
        zone: Option<String>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        cell: Option<String>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        index: Option<u32>,
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RandomRequest {
    pub random_type: RandomType,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dice_type: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dice_count: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub draw_from: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub draw_count: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub shuffle_zone: Option<String>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RandomType {
    Roll,
    Draw,
    Shuffle,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Fact {
    pub fact_type: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub component_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub zone: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub position: Option<Position>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub properties: Option<serde_json::Value>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub previous_visibility: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub new_visibility: Option<String>,
}
