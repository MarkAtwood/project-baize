//! Commitment preimage for the commit-reveal protocol.
//!
//! A commitment hides a player's value until every player has committed, and
//! binds that player to the value afterwards. Both properties depend on what
//! goes into the hash, not just on the hash itself, so the preimage is built
//! in one place and used by the commit and reveal paths of both engines.
//!
//! The encoding follows `RunCommitmentInput` of
//! draft-atwood-mls-zero-trust-services, with Baize's own identifiers in
//! place of the MLS ones:
//!
//! ```text
//! SHA-256( "baize commitment v1"
//!          || uint64be(round)
//!          || uint32be(len(player)) || player
//!          || uint32be(len(nonce))  || nonce
//!          || uint32be(len(value))  || value )
//! ```
//!
//! Each part earns its place:
//!
//! - The **domain label** keeps a commitment from being mistaken for, or
//!   replayed as, any other hash this project computes.
//! - The **round** keeps a commitment from being replayed in a later round of
//!   the same game. Without it, a player whose value became public in one
//!   round and who commits the same value in the next publishes that value
//!   to anyone who kept the old hash.
//! - The **player** keeps one player from copying another's commitment. A
//!   copier cannot open a hash that names someone else, and in a game such as
//!   rock-paper-scissors copying would otherwise force a draw on demand.
//! - The **length prefixes** make the split between the fields unambiguous.
//!   Concatenating with a separator does not: with `value|nonce`, the pairs
//!   `("a", "b|c")` and `("a|b", "c")` produce the same hash, so "what was
//!   committed" would not be well defined for any value that can contain the
//!   separator.
//!
//! A commitment is not bound to the game instance, because the engine is a
//! pure state machine with no identifier for one. That costs nothing here:
//! replaying your own commitment into another game gains you nothing, and
//! replaying someone else's fails on the player binding.

use sha2::{Digest, Sha256};

/// Domain separator. A new value for any change to the preimage layout.
const DOMAIN: &[u8] = b"baize commitment v1";

/// Compute the commitment for `value` under `nonce`, as lowercase hex.
///
/// `round` is [`RuntimeState::commit_round`](crate::runtime::RuntimeState),
/// read before the commit is applied; the reveal reads the same value,
/// because the round advances only once every commitment has been opened.
///
/// # Examples
///
/// ```
/// use baize_engine::commitment::commitment;
///
/// let c = commitment(0, "player1", "5f3a...", "rock");
/// assert_eq!(c.len(), 64);
/// // The same inputs under a different player do not match.
/// assert_ne!(c, commitment(0, "player2", "5f3a...", "rock"));
/// ```
pub fn commitment(round: u64, player: &str, nonce: &str, value: &str) -> String {
    let mut h = Sha256::new();
    h.update(DOMAIN);
    h.update(round.to_be_bytes());
    for field in [player, nonce, value] {
        // A u32 length is enough: actions are length-capped far below 4 GiB.
        h.update((field.len() as u32).to_be_bytes());
        h.update(field.as_bytes());
    }
    format!("{:x}", h.finalize())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The hash is 32 bytes, rendered as 64 lowercase hex digits.
    #[test]
    fn commitment_is_hex_sha256() {
        let c = commitment(0, "p1", "nonce", "rock");
        assert_eq!(c.len(), 64);
        assert!(
            c.chars()
                .all(|ch| ch.is_ascii_hexdigit() && !ch.is_uppercase())
        );
    }

    /// The same inputs always give the same commitment.
    #[test]
    fn commitment_is_deterministic() {
        assert_eq!(
            commitment(7, "p1", "nonce", "rock"),
            commitment(7, "p1", "nonce", "rock")
        );
    }

    /// Each bound field changes the commitment on its own.
    #[test]
    fn every_field_is_bound() {
        let base = commitment(0, "p1", "nonce", "rock");
        assert_ne!(base, commitment(1, "p1", "nonce", "rock"), "round");
        assert_ne!(base, commitment(0, "p2", "nonce", "rock"), "player");
        assert_ne!(base, commitment(0, "p1", "other", "rock"), "nonce");
        assert_ne!(base, commitment(0, "p1", "nonce", "paper"), "value");
    }

    /// Length prefixes keep the field boundaries unambiguous: the pairs that
    /// collide under `value|nonce` concatenation do not collide here.
    #[test]
    fn field_boundaries_are_unambiguous() {
        assert_ne!(
            commitment(0, "p1", "b|c", "a"),
            commitment(0, "p1", "c", "a|b"),
        );
        // The same shift across the player boundary is also distinguished.
        assert_ne!(
            commitment(0, "p", "1nonce", "rock"),
            commitment(0, "p1", "nonce", "rock"),
        );
    }

    /// An empty value is still committed to, and differs from an absent one
    /// only in the value field; it must not collide with a short nonce.
    #[test]
    fn empty_fields_are_distinguished() {
        assert_ne!(commitment(0, "p1", "n", ""), commitment(0, "p1", "", "n"));
    }
}
