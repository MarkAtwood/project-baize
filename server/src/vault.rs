use std::collections::HashMap;
use std::fmt;

use rand::Rng;
use rand::SeedableRng;
use rand_chacha::ChaCha20Rng;

use baize_engine::commitment::{self, SEED_LEN};

/// Hidden state vault.
///
/// Stores server-only state that clients must not see:
/// - Deck orders (shuffled sequences of component IDs)
/// - Hidden zone contents
/// - Per-player filtered state views
///
/// Uses ChaCha20 for cryptographically fair randomness.
///
/// # The seed is committed to, not just kept
///
/// The vault draws one 32-byte seed when the room opens and derives every
/// random value in the room from it, indexed by a draw counter. The server
/// publishes [`Vault::commitment`] in the welcome message, before any player
/// has acted, and reveals the seed with [`Vault::reveal`] when the game
/// finishes. A player can then recompute the rolls and check that the server
/// published what it had already committed to, which is what stops a server
/// from rolling again when it dislikes a result. The derivation lives in
/// [`baize_engine::commitment`], which the Python engine mirrors, so a client
/// in either language reaches the same verdict.
///
/// Each operation takes the next draw number and derives its own generator,
/// so a verifier never has to reproduce the order in which this generator
/// consumed words.
///
/// **Security**: Debug output is redacted to prevent secret leakage
/// through panic backtraces or log messages. The seed is a secret until the
/// reveal: it is every future roll of the room.
pub struct Vault {
    /// The committed seed. Secret until the game finishes.
    seed: [u8; SEED_LEN],
    /// Number of randomness-consuming operations so far. The next one takes
    /// `draw`, then this advances.
    draw: u64,
    /// Whether the seed has been published. Set by [`Vault::reveal_once`].
    revealed: bool,
    /// Hidden deck orders, keyed by zone name.
    /// Each entry is an ordered list of component IDs (top of deck = last element).
    decks: HashMap<String, Vec<String>>,
    /// Per-player hidden facts that have not yet been revealed.
    hidden_facts: HashMap<String, Vec<HiddenFact>>,
}

impl fmt::Debug for Vault {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Vault")
            .field(
                "decks",
                &format_args!("<{} zones redacted>", self.decks.len()),
            )
            .field(
                "hidden_facts",
                &format_args!("<{} players redacted>", self.hidden_facts.len()),
            )
            .field("seed", &"<redacted>")
            .field("draw", &self.draw)
            .field("revealed", &self.revealed)
            .finish()
    }
}

/// A fact stored in the vault that is hidden from one or more players.
#[derive(Debug, Clone)]
pub struct HiddenFact {
    pub zone: String,
    pub component_id: String,
    pub properties: serde_json::Value,
}

impl Default for Vault {
    fn default() -> Self {
        Self::new()
    }
}

impl Vault {
    pub fn new() -> Self {
        Self::from_seed(rand::random())
    }

    /// Seed the vault with a specific value (for reproducible tests).
    ///
    /// The `u64` is widened to the full seed, so the same argument still
    /// gives the same sequence.
    pub fn with_seed(seed: u64) -> Self {
        let mut bytes = [0u8; SEED_LEN];
        bytes[..8].copy_from_slice(&seed.to_be_bytes());
        Self::from_seed(bytes)
    }

    fn from_seed(seed: [u8; SEED_LEN]) -> Self {
        Self {
            seed,
            draw: 0,
            revealed: false,
            decks: HashMap::new(),
            hidden_facts: HashMap::new(),
        }
    }

    /// The commitment to this vault's seed, as lowercase hex.
    ///
    /// Published in the welcome message, before any player has acted.
    pub fn commitment(&self) -> String {
        commitment::seed_commitment(&self.seed)
    }

    /// The seed as lowercase hex and the number of draws made, the first
    /// time this is called; `None` afterwards.
    ///
    /// Publishing the seed ends the room's randomness: every remaining roll
    /// and shuffle becomes predictable. Only the game-finished path calls
    /// this, and the once-only answer is what keeps a second call on a
    /// finished game from republishing it.
    pub fn reveal_once(&mut self) -> Option<(String, u64)> {
        if self.revealed {
            return None;
        }
        self.revealed = true;
        let hex = self.seed.iter().map(|b| format!("{b:02x}")).collect();
        Some((hex, self.draw))
    }

    /// The draw number the most recent randomness-consuming operation used.
    ///
    /// Returns `None` before the first such operation. The room holds the
    /// vault under a mutex for the whole of a message, so the value read here
    /// is always the one the call just above produced.
    pub fn last_draw(&self) -> Option<u64> {
        self.draw.checked_sub(1)
    }

    /// Take the next draw number and the generator that belongs to it.
    fn next_draw(&mut self) -> (u64, ChaCha20Rng) {
        let draw = self.draw;
        self.draw += 1;
        (
            draw,
            ChaCha20Rng::from_seed(commitment::draw_key(&self.seed, draw)),
        )
    }

    /// Register a deck's initial contents (component IDs).
    ///
    /// Preconditions:
    /// - zone name must not be empty
    /// - component IDs must not contain empty strings
    pub fn register_deck(&mut self, zone: &str, component_ids: Vec<String>) {
        debug_assert!(!zone.is_empty(), "vault: deck zone name must not be empty");
        debug_assert!(
            component_ids.iter().all(|id| !id.is_empty()),
            "vault: register_deck component_ids must not contain empty strings"
        );
        self.decks.insert(zone.to_string(), component_ids);
    }

    /// Returns true if a deck with the given zone name exists.
    pub fn deck_exists(&self, zone: &str) -> bool {
        self.decks.contains_key(zone)
    }

    /// Returns the number of cards remaining in the given deck, or 0 if the deck
    /// does not exist.
    pub fn deck_size(&self, zone: &str) -> usize {
        self.decks.get(zone).map_or(0, |d| d.len())
    }

    /// Store a hidden fact.
    ///
    /// Precondition: player name must not be empty.
    pub fn add_hidden_fact(&mut self, player: &str, fact: HiddenFact) {
        debug_assert!(
            !player.is_empty(),
            "vault: add_hidden_fact player must not be empty"
        );
        self.hidden_facts
            .entry(player.to_string())
            .or_default()
            .push(fact);
    }

    /// Retrieve and clear hidden facts for a player (on revelation).
    pub fn take_hidden_facts(&mut self, player: &str) -> Vec<HiddenFact> {
        self.hidden_facts.remove(player).unwrap_or_default()
    }
}

/// Roll N dice with the given number of faces. Returns a vec of results.
///
/// Preconditions:
/// - `faces` must be >= 1 (a zero-faced die is nonsensical and panics in random_range)
/// - `count` must be >= 1 (rolling zero dice is a no-op; caller should not request it)
///
/// Postcondition: every result is in [1, faces].
pub fn roll_dice(vault: &mut Vault, count: u32, faces: u32) -> Vec<u32> {
    assert!(faces >= 1, "vault: dice faces must be >= 1, got {faces}");
    assert!(count >= 1, "vault: dice count must be >= 1, got {count}");

    // Dice come from the seed directly rather than from a generator, so a
    // verifying client recomputes one hash per die and never has to
    // reproduce a stream. See `baize_engine::commitment::die`.
    let draw = vault.draw;
    vault.draw += 1;
    let results: Vec<u32> = (0..count)
        .map(|i| commitment::die(&vault.seed, draw, i, faces))
        .collect();

    debug_assert!(
        results.iter().all(|&r| r >= 1 && r <= faces),
        "vault: postcondition failed — roll result out of [1, {faces}]"
    );
    debug_assert_eq!(
        results.len(),
        count as usize,
        "vault: postcondition failed — expected {count} results, got {}",
        results.len()
    );

    results
}

/// Draw N cards from the top of a named deck zone.
///
/// Returns `Ok(drawn_cards)` on success. If the deck has fewer than `count`
/// cards, draws as many as available.
///
/// Returns `Err` if the deck zone does not exist (caller should check first).
///
/// Postcondition: deck size decreases by exactly the number of cards returned.
pub fn draw_cards(vault: &mut Vault, zone: &str, count: u32) -> Result<Vec<String>, String> {
    let deck = match vault.decks.get_mut(zone) {
        Some(d) => d,
        None => return Err(format!("vault: deck zone '{zone}' does not exist")),
    };

    let size_before = deck.len();
    let n = (count as usize).min(deck.len());
    let start = deck.len() - n;
    let drawn = deck.split_off(start);

    debug_assert_eq!(
        deck.len(),
        size_before - drawn.len(),
        "vault: postcondition failed — deck size mismatch after draw"
    );

    Ok(drawn)
}

/// Shuffle a deck zone in place using the vault's RNG.
///
/// Returns `Err` if the deck zone does not exist (caller should check first).
///
/// Postcondition: deck size is unchanged after shuffle (permutation, not lossy).
pub fn shuffle_zone(vault: &mut Vault, zone: &str) -> Result<(), String> {
    if !vault.decks.contains_key(zone) {
        return Err(format!("vault: deck zone '{zone}' does not exist"));
    }

    // The draw is taken before the deck is borrowed, so the shuffle of a
    // missing zone never consumes one.
    let (_draw, mut rng) = vault.next_draw();
    let deck = vault
        .decks
        .get_mut(zone)
        .expect("vault: deck zone checked above");
    let size_before = deck.len();
    shuffle(deck, &mut rng);

    debug_assert_eq!(
        deck.len(),
        size_before,
        "vault: postcondition failed — deck size changed after shuffle"
    );

    Ok(())
}

/// Fisher-Yates shuffle.
fn shuffle<T>(slice: &mut [T], rng: &mut ChaCha20Rng) {
    let len = slice.len();
    for i in (1..len).rev() {
        let j = rng.random_range(0..=i);
        slice.swap(i, j);
    }
}
