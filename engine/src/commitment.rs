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
//!
//! # The server's randomness
//!
//! A trusted server that rolls dice is trusted twice: once to roll fairly,
//! and once not to roll again when it dislikes the result. The second is the
//! one a commitment can remove. Decision 8 of docs/design.md settles it as
//! commit-reveal at the transport level, and this is its preimage.
//!
//! The server draws a 32-byte seed when the room opens, publishes
//! [`seed_commitment`] in the welcome message before any player has acted,
//! and derives every random value in the room from that seed and a draw
//! counter. When the game finishes it reveals the seed. Anyone holding the
//! commitment, the broadcast results and the revealed seed can recompute the
//! rolls and check that the server published what it had already committed
//! to:
//!
//! ```text
//! seed_commitment := SHA-256( "baize randomness v1"
//!                             || uint32be(32) || seed )
//!
//! draw_key(draw)  := SHA-256( "baize randomness v1"
//!                             || uint32be(32) || seed
//!                             || uint64be(draw) )
//!
//! die(draw, i, f) := 1 + uint64be( SHA-256( "baize randomness v1"
//!                                           || uint32be(32) || seed
//!                                           || uint64be(draw)
//!                                           || uint32be(i)
//!                                           || uint32be(f) )[0..8] ) % f
//! ```
//!
//! The three preimages have three different lengths, so no value of one can
//! be read as a value of another.
//!
//! The **draw counter** gives each randomness-consuming operation its own
//! independent derivation, indexed by a number that goes on the wire. That
//! is what makes a roll checkable in another language: a verifier recomputes
//! the hash for its draw and index, and never has to reproduce the order in
//! which this engine's generator consumed words. The **index** separates the
//! dice of one roll, and the **faces** pin how a word is read, so the same
//! word cannot be published as a d6 in one telling and a d20 in another.
//!
//! What this does not give is a seed no single party chose. The server
//! commits before play and cannot change its mind afterwards, but it drew
//! the seed alone and could have drawn it many times before publishing.
//! Removing that is what the public key run of
//! draft-atwood-mls-zero-trust-services is for, where every participant
//! contributes; see docs/bindings/mls.md.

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

/// Domain separator for the server's randomness. A new value for any change
/// to the preimage layout.
const RANDOMNESS_DOMAIN: &[u8] = b"baize randomness v1";

/// Length of a randomness seed, in bytes: a ChaCha20 key.
pub const SEED_LEN: usize = 32;

/// Start the preimage shared by all three randomness derivations.
fn seed_preimage(seed: &[u8; SEED_LEN]) -> Sha256 {
    let mut h = Sha256::new();
    h.update(RANDOMNESS_DOMAIN);
    h.update((SEED_LEN as u32).to_be_bytes());
    h.update(seed);
    h
}

/// Commit to a randomness `seed`, as lowercase hex.
///
/// The server publishes this when the room opens and reveals the seed when
/// the game finishes. See the [module documentation](self) for why each part
/// of the preimage is there.
///
/// # Examples
///
/// ```
/// use baize_engine::commitment::seed_commitment;
///
/// let c = seed_commitment(&[0u8; 32]);
/// assert_eq!(c.len(), 64);
/// assert_ne!(c, seed_commitment(&[1u8; 32]));
/// ```
pub fn seed_commitment(seed: &[u8; SEED_LEN]) -> String {
    format!("{:x}", seed_preimage(seed).finalize())
}

/// The generator key for one draw.
///
/// Operations that consume an unpredictable number of words — a shuffle —
/// seed a generator with this instead of deriving words one at a time, so
/// each draw still stands on its own.
pub fn draw_key(seed: &[u8; SEED_LEN], draw: u64) -> [u8; SEED_LEN] {
    let mut h = seed_preimage(seed);
    h.update(draw.to_be_bytes());
    h.finalize().into()
}

/// Die `index` of draw `draw`, a value in `1..=faces`.
///
/// # Panics
///
/// Panics if `faces` is zero. A zero-faced die has no values to return and
/// every caller rejects one before reaching here.
pub fn die(seed: &[u8; SEED_LEN], draw: u64, index: u32, faces: u32) -> u32 {
    assert!(faces >= 1, "commitment: dice faces must be >= 1");
    let mut h = seed_preimage(seed);
    h.update(draw.to_be_bytes());
    h.update(index.to_be_bytes());
    h.update(faces.to_be_bytes());
    let digest = h.finalize();
    let word = u64::from_be_bytes(digest[..8].try_into().expect("8 bytes of a 32-byte digest"));
    // ponytail: plain modulo, not rejection sampling. The bias is at most
    // faces / 2^64 — below 1 part in 10^16 for any die a game uses — and
    // rejection sampling would make the derivation harder to reimplement in
    // a verifying client, which is the property being bought here. Upgrade
    // path if a caller ever needs an unbiased range wider than a die:
    // rejection-sample over successive 8-byte windows of the digest.
    1 + (word % u64::from(faces)) as u32
}

/// Parse a 32-byte seed from lowercase hex, as it travels on the wire.
pub fn parse_seed(hex: &str) -> Option<[u8; SEED_LEN]> {
    if hex.len() != SEED_LEN * 2 {
        return None;
    }
    let mut out = [0u8; SEED_LEN];
    for (byte, pair) in out.iter_mut().zip(hex.as_bytes().chunks_exact(2)) {
        let s = std::str::from_utf8(pair).ok()?;
        *byte = u8::from_str_radix(s, 16).ok()?;
    }
    Some(out)
}

/// Check a revealed seed against its commitment and against a roll the server
/// published: the whole client-side verification, in one call.
///
/// Returns `false` if the seed is not the hex of 32 bytes, does not match
/// `commitment`, or does not reproduce `results`.
///
/// # Examples
///
/// ```
/// use baize_engine::commitment::{die, seed_commitment, verify_roll};
///
/// let seed = [7u8; 32];
/// let commitment = seed_commitment(&seed);
/// let seed_hex: String = seed.iter().map(|b| format!("{b:02x}")).collect();
/// let roll: Vec<u32> = (0..2).map(|i| die(&seed, 3, i, 6)).collect();
///
/// assert!(verify_roll(&commitment, &seed_hex, 3, 6, &roll));
/// // A server that re-rolled after seeing the result cannot pass.
/// assert!(!verify_roll(&commitment, &seed_hex, 3, 6, &[6, 6]));
/// ```
pub fn verify_roll(
    commitment: &str,
    seed_hex: &str,
    draw: u64,
    faces: u32,
    results: &[u32],
) -> bool {
    if faces == 0 {
        return false;
    }
    let Some(seed) = parse_seed(seed_hex) else {
        return false;
    };
    if seed_commitment(&seed) != commitment {
        return false;
    }
    results
        .iter()
        .enumerate()
        .all(|(i, &got)| got == die(&seed, draw, i as u32, faces))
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

    // --- The server's randomness ---

    /// Every die lands in range, for every die a game definition can ask for.
    #[test]
    fn dice_are_in_range() {
        let seed = [3u8; SEED_LEN];
        for faces in [2, 4, 6, 8, 10, 12, 20, 100] {
            for index in 0..64 {
                let d = die(&seed, 0, index, faces);
                assert!(d >= 1 && d <= faces, "d{faces} rolled {d}");
            }
        }
    }

    /// A one-faced die is the degenerate case, not an error.
    #[test]
    fn a_one_faced_die_always_shows_one() {
        assert_eq!(die(&[0u8; SEED_LEN], 0, 0, 1), 1);
    }

    /// Each bound field changes the derivation on its own. Without the draw
    /// the server could republish one roll as another; without the index
    /// every die of a roll would show the same face; without the faces the
    /// same word could be read as a d6 or a d20.
    #[test]
    fn every_randomness_field_is_bound() {
        let seed = [9u8; SEED_LEN];
        let base = die(&seed, 0, 0, 100);
        assert_ne!(base, die(&seed, 1, 0, 100), "draw");
        assert_ne!(base, die(&seed, 0, 1, 100), "index");
        assert_ne!(base, die(&[8u8; SEED_LEN], 0, 0, 100), "seed");
        // faces changes the word, not only the reduction: a d100 and a d99
        // reading the same word would usually agree, these do not.
        let all_agree = (0..16).all(|i| die(&seed, 0, i, 100) == die(&seed, 0, i, 99));
        assert!(!all_agree, "faces");
    }

    /// The three preimages cannot be confused for one another.
    #[test]
    fn the_three_derivations_are_separated() {
        let seed = [1u8; SEED_LEN];
        let commitment_hex = seed_commitment(&seed);
        let key_hex: String = draw_key(&seed, 0)
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect();
        assert_ne!(commitment_hex, key_hex);
    }

    /// Each draw gets its own generator key.
    #[test]
    fn draw_keys_differ_by_draw() {
        let seed = [2u8; SEED_LEN];
        assert_ne!(draw_key(&seed, 0), draw_key(&seed, 1));
        assert_eq!(draw_key(&seed, 7), draw_key(&seed, 7));
    }

    /// Hex parsing accepts what the wire carries and rejects the rest.
    #[test]
    fn seed_hex_round_trips() {
        let seed = [0xabu8; SEED_LEN];
        let hex: String = seed.iter().map(|b| format!("{b:02x}")).collect();
        assert_eq!(parse_seed(&hex), Some(seed));
        assert_eq!(parse_seed(""), None, "empty");
        assert_eq!(parse_seed(&hex[..62]), None, "too short");
        assert_eq!(parse_seed(&format!("{hex}00")), None, "too long");
        assert_eq!(parse_seed(&"zz".repeat(SEED_LEN)), None, "not hex");
    }

    /// Verification accepts the server's own roll and rejects every way of
    /// telling it differently.
    #[test]
    fn verification_rejects_a_changed_story() {
        let seed = [5u8; SEED_LEN];
        let c = seed_commitment(&seed);
        let hex: String = seed.iter().map(|b| format!("{b:02x}")).collect();
        let roll: Vec<u32> = (0..3).map(|i| die(&seed, 4, i, 6)).collect();

        assert!(verify_roll(&c, &hex, 4, 6, &roll), "the honest roll");

        let other: String = [6u8; SEED_LEN].iter().map(|b| format!("{b:02x}")).collect();
        assert!(!verify_roll(&c, &other, 4, 6, &roll), "a substituted seed");
        assert!(!verify_roll(&c, &hex, 5, 6, &roll), "another draw's roll");
        assert!(!verify_roll(&c, &hex, 4, 20, &roll), "a die of other faces");
        assert!(!verify_roll(&c, &hex, 4, 6, &[6, 6, 6]), "an invented roll");
        assert!(!verify_roll(&c, &hex, 4, 0, &roll), "a zero-faced die");
        assert!(
            !verify_roll(&c, "nonsense", 4, 6, &roll),
            "a malformed seed"
        );
    }

    /// An empty result list verifies against any committed seed: there is
    /// nothing to check. Callers that must see a roll check its length.
    #[test]
    fn an_empty_roll_is_vacuous() {
        let seed = [0u8; SEED_LEN];
        let hex: String = seed.iter().map(|b| format!("{b:02x}")).collect();
        assert!(verify_roll(&seed_commitment(&seed), &hex, 0, 6, &[]));
    }
}
