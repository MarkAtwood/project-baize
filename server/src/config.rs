//! Server-wide security configuration with sensible defaults.

/// Maximum WebSocket message size in bytes (64 KB).
pub const MAX_MESSAGE_SIZE: usize = 64 * 1024;

/// Maximum messages per second per connection (sliding window).
pub const MAX_MESSAGES_PER_SECOND: usize = 30;

/// Idle connection timeout (5 minutes).
pub const IDLE_TIMEOUT_SECS: u64 = 300;

/// Maximum rooms per server.
pub const MAX_ROOMS: usize = 100;

/// Maximum connections per IP address.
pub const MAX_CONNECTIONS_PER_IP: usize = 10;

/// Maximum room ID length.
pub const MAX_ROOM_ID_LENGTH: usize = 64;

/// Maximum dice per single roll request.
pub const MAX_DICE_COUNT: u32 = 100;

/// Maximum dice faces (prevents absurdly large ranges).
pub const MAX_DICE_FACES: u32 = 1000;

/// Maximum cards per single draw request.
pub const MAX_DRAW_COUNT: u32 = 1000;

/// Maximum zone name length for random requests.
pub const MAX_ZONE_NAME_LENGTH: usize = 128;

/// Maximum outbound message queue depth per player connection.
/// If a player's queue is full, the connection is dropped.
pub const MAX_OUTBOUND_QUEUE: usize = 256;

/// Maximum moves per game before auto-finish (DoS prevention).
pub const MAX_MOVES_PER_GAME: u64 = 10_000;

/// Maximum length for action string fields (component_id, zone, etc.).
pub const MAX_ACTION_FIELD_LENGTH: usize = 256;

/// Maximum total WebSocket connections across all IPs.
pub const MAX_TOTAL_CONNECTIONS: usize = 500;

/// Maximum events per game before rejecting further moves (DoS prevention).
pub const MAX_EVENTS_PER_GAME: u64 = 100_000;

/// Default claim window timeout in seconds.
/// If the game definition specifies a timeout, that takes precedence.
pub const DEFAULT_CLAIM_TIMEOUT_SECS: u64 = 30;

/// Maximum claim string length.
pub const MAX_CLAIM_LENGTH: usize = 128;

/// Maximum serialized state size in bytes (10 MB).
/// Engine checks this periodically; server reserves the constant for future use.
#[allow(dead_code)]
pub const MAX_STATE_SIZE: usize = 10 * 1024 * 1024;

/// Whether `name` is a plain game file name, safe to join onto `games/`.
///
/// `GET /games/{file}` lets the network name a path, and `games/` sits beside
/// the data directory in the container, so this is a trust boundary: only a
/// bare `*.json` of ASCII letters, digits, hyphens and underscores passes.
/// Separators, parent references, absolute paths, percent-decoded tricks,
/// dotfiles and non-ASCII all fail, and they fail before the disk is touched.
///
/// It is an allow-list rather than a deny-list on purpose. The corpus's own
/// names are all of this shape, so the permitted set costs nothing, and a
/// deny-list of the traversals anyone has thought of is the kind that lets
/// the next one through.
pub fn is_plain_game_file(name: &str) -> bool {
    let Some(stem) = name.strip_suffix(".json") else {
        return false;
    };
    !stem.is_empty()
        && name.len() <= 128
        && !stem.starts_with('.')
        && stem
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
}

#[cfg(test)]
mod game_file_tests {
    use super::is_plain_game_file;

    #[test]
    fn the_corpus_own_names_pass() {
        for name in [
            "tic-tac-toe.json",
            "go.json",
            "colossal-cave-350.json",
            "mafia-de-cuba.json",
            "red_black.json",
        ] {
            assert!(is_plain_game_file(name), "{name} should be allowed");
        }
    }

    #[test]
    fn traversal_is_refused() {
        for name in [
            "../secrets.json",
            "..%2Fsecrets.json",
            "../../etc/passwd.json",
            "games/../../x.json",
            "/etc/passwd.json",
            "sub/dir.json",
            "a\\b.json",
            ".json",
            "..json",
            ".hidden.json",
        ] {
            assert!(!is_plain_game_file(name), "{name} should be refused");
        }
    }

    #[test]
    fn only_json_is_served() {
        for name in ["chess", "chess.txt", "chess.json.txt", "chess.JSON", ""] {
            assert!(!is_plain_game_file(name), "{name:?} should be refused");
        }
    }

    #[test]
    fn a_nul_or_newline_cannot_hide_in_the_name() {
        assert!(!is_plain_game_file("chess\0.json"));
        assert!(!is_plain_game_file("chess\n.json"));
        assert!(!is_plain_game_file("ches s.json"));
    }

    #[test]
    fn a_name_that_is_not_ascii_is_refused() {
        // Not because such a name is dangerous in itself, but because the
        // allow-list has no reason to admit what the corpus does not use, and
        // a Unicode name invites normalisation differences between the
        // listing and the fetch.
        assert!(!is_plain_game_file("sch\u{00e8}ss.json"));
        assert!(!is_plain_game_file("\u{4e2d}\u{56fd}\u{8c61}\u{68cb}.json"));
    }

    #[test]
    fn an_overlong_name_is_refused() {
        let long = format!("{}.json", "a".repeat(200));
        assert!(!is_plain_game_file(&long));
    }
}
