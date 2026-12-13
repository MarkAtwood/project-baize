# Baize — Optional Binding: MLS Zero-Trust Services

This document describes how the Tier 3 authority declaration maps onto an
MLS group that runs the serverless zero-trust services. This binding is
optional — the game schema is transport-independent.

`BINDING-SCENE.md` binds the **view**. This document binds the **trust
provider**. The two are independent: a table can use either, both, or
neither.

It tracks these documents (mls-zero-trust-services repository, revision
`b323206`):

- `draft-atwood-mls-zero-trust-services` — the trust model and the two MLS
  application components ("core").
- `draft-atwood-mls-zt-randomness` — beacon, uniform integers, shuffles,
  public sortition ("randomness").
- `draft-atwood-mls-zt-deal` — shuffle and deal, profile 3 ("deal").
- `draft-atwood-mls-zt-ballot`, `draft-atwood-mls-zt-secure-sum` — profiles
  2 and 4, and profile 1. Not needed by any current game definition.
- `guides/` — constructions not yet specified, with a catalogue in
  `guides/README.md`.

Where a guide and a draft differ, the draft wins. `emls-zero-trust`
implements both components and all four profiles in Rust.

## Why This Binding Exists

`DESIGN.md` states that the authority declaration "tells *any trust
provider* — server, peer-to-peer protocol, blockchain, or future mechanism
— exactly what trust services the game requires." An MLS group running the
zero-trust components is the first such provider that is fully specified.
This document is the mapping, and it records honestly which games the
mapping cannot carry.

## Concept Mapping

| Baize | MLS zero-trust | Notes |
|-------|----------------|-------|
| Room / table | MLS group | One group per table |
| Seat | Leaf index | Pinned at run open, with the leaf's signature key |
| Spectator | Group member that is not a participant | Gets every result, guaranteed nothing (core §Security) |
| Move sequencing | Commit order | The DS orders Commits; see "Ordering and Races" |
| Event log (BLAKE3 chain) | Epoch chain | Redundant under MLS; keep it for replay, not for integrity |
| `server_only` entry | A component, or nothing | See "Services Per Operation" |
| `trust_mode` | The set of components in use | One string is not enough; see "Limitations" |
| Hidden-state vault | Profile 3 run state in the GroupContext | No party holds plaintext |
| `request_random` → `RandomResult` | Commit-reveal run + `RunOutput` | randomness §Uniform Integers |
| Claim window timeout | Run deadline + abort with blame | core §Aborting a Run |
| `timeout_result` | What a post-seal abort means | core requires the application to define this |
| Time control (`seconds`, `increment`) | — | No construction; see "What Needs a Trusted Server" |

## Visibility Is the Hinge

In trusted-server mode the server holds all state and filters per
recipient. **An MLS group has no filter**: every member reads everything in
the GroupContext. So each visibility form becomes a distinct cryptographic
obligation, and the schema already distinguishes exactly the right four.
Across the 64 game definitions:

| `zones[*].visibility` | Count | MLS binding |
|---|---|---|
| `public` | 235 | Group state. No component. |
| `hidden` | 37 | Profile 3 positions that are never dealt. |
| `{private: owner}` | 26 | Profile 3 private deal to the owner's leaf index. |
| `{private: <named seat>}` | 1 | Profile 3 private deal to that leaf (fury-of-dracula). |
| `{private: others}` | 1 | **No construction.** See "Inverted Deal". |

The counts are per zone declaration. One game can still need a construction
its zones do not name: `clue`'s hands are `{private: owner}`, but its
`disprove` phase shows a card to one other player, which is the inverted
deal again.

298 of 300 zone declarations map onto a specified profile. That is the
headline result of this binding: the visibility model was already the right
shape.

The cost is that the mapping is not free. Every `private` or `hidden` zone
becomes a profile 3 run with real bytes in the GroupContext — this is not a
transport swap, it is cryptography per zone.

## Services Per Operation

`authority.server_only` entries fall into five classes. The class, not the
string, decides the binding.

### 1. No trust required (~20 entries)

`scoring`, `final_scoring`, `score_completed_features`, `score_calculation`,
`combat_resolution`, `resolve_combat`, `resolve_round`, `resolve_strikes`,
`assess_damage`, `life_death_determination`, `step_advancement`,
`influence_track_updates`, `resource_market_pricing`, `restock_resources`,
`trail_maturation`, `bounding_box_agreement`, `determine_player_order`,
`place_reinforcements`, `resolve_side_pots`, `transfer(pass_staging, hand)`.

These are deterministic functions of state the players can see. Under MLS
every member recomputes them and the Commit supplies agreement, so they
need no component at all. They are Tier 2 work listed as Tier 3 because the
server happens to do them.

### 2. Public randomness → commit-reveal (core §Commit-Reveal, randomness)

`roll_dice`, `roll(dice)`, `roll(2d6)`, `roll(casting_sticks)`,
`roll_intercept`, `roll_dice(attack|defend|die|d6)`,
`distribute_resources(roll_result)`.

A run with `max_value_length` 0 is a beacon. Draw integers by rejection
sampling with an application label, as randomness §Uniform Integers
specifies, and never reuse a label.

Two rounds of Commits per roll. For a game that rolls every turn
(backgammon, yahtzee, pig, snakes-and-ladders) that is the dominant cost of
play, and it is irreducible: core §"Why the MLS Exporter Is Not Enough"
shows that a value any one party derives alone is unpredictable but not
fair.

### 3. Private randomness → profile 3, not a beacon

`roll_dice` in `liars-dice.json`, where the `cup` zone is
`{private: owner}`.

A beacon is public, so it is the wrong answer here: liar's dice needs dice
that are random *and* secret to their owner. Bind it as a deal — a deck
whose cards are face values, dealt privately — not as a roll. The
declaration cannot currently tell the two apart, which is the reason for
the typed-service recommendation below.

### 4. Hidden decks and tiles → profile 3 (deal)

`shuffle(deck|bag|wall|stock|pool|tile_bag|draw_pile|tile_deck|player_deck|infection_deck|power_plant_deck)`,
`deal(…)`, `draw(…)`, `reveal(deck, community)`, `burn(deck, discard)`,
`cut(deck, cut_card)`, `reshuffle(…)`, `select_envelope(…)`,
`reserve(wall, dead_wall)`, `hidden_stockpile_state`.

Round 0 publishes keys, round 1 is one proven shuffle per participant, and
each later round deals positions privately or publicly. Mappings worth
naming:

- **Burn** — never deal the position. A burned card is simply a position
  that stays encrypted.
- **Public reveal** (flop, dora indicator, discard) — deal with recipient
  `0xFFFFFFFF`.
- **Showing a held card** — a later round deals the same position in
  public, and its holder publishes its share too.
- **Reshuffle mid-game** — a new run. The deck is the remaining positions;
  the old run's state is dropped when it ends.
- **Clue's envelope** — three positions that are never dealt. An accusation
  is a public deal of them, which ends the game. This is how the physical
  game works, and it falls out of profile 3 for free. Clue's *suggestions*
  do not: see below.

### 5. Sealed state fixed at setup → commit-reveal plus an end audit

`validate_placement(ship_type, start_cell, orientation)`, `resolve_fire`,
`reveal_sunk_ship` (battleship); `store_hidden_ranks`,
`validate_placement(piece_type, cell)` (stratego); `store_secret_code`,
`compute_feedback(guess, secret_code)` (mastermind); `collect_orders`,
`store_secret_orders`, `reveal_orders` (diplomacy).

`guides/sealed-boards.md` gives the construction: one commitment per cell,
answer a query by opening one cell, open everything at the end, and every
member checks the board obeyed the rules. Diplomacy's simultaneous orders
are `guides/simultaneous-reveal.md`, which is the commit-reveal component
with the output step dropped.

**This class trades prevention for attribution.** A player can commit an
illegal fleet, or answer "miss" when it was a hit, and is caught at the
final reveal rather than at the move. That is sound when the penalty
lands — the cheat is certain to be detected and the game is awarded against
the cheater — which is what `timeout_result` already expresses. It is not
sound if value leaves the table before the audit.

### 6. Sealed bids → `guides/auctions.md`

`auction_resolution(bids)` (power-grid). Power Grid's auction is turn-based
raise-or-pass, so a deadline per turn is enough; no open-outcry timing is
needed.

## Hidden Movement

`scotland-yard` (`mr_x_position`, `mr_x_movement`, `reveal_mr_x(...)`) and
`fury-of-dracula` (`dracula_position`, `dracula_trail`, `dracula_movement`)
need something the guides do not have: a hidden position that *moves*,
where each move must be legal with respect to a predecessor nobody can see.
`sealed-boards` covers a board fixed at setup, not this.

Both games are still playable with the specified components, because both
force the hider to reveal on a schedule:

1. Each turn the hider commits to its new position, binding the commitment
   as core §Commit Phase requires. The transport or power it used is
   public, as in the physical games.
2. A seeker landing on a cell raises a capture claim; the hider answers it
   at once.
3. At every scheduled reveal — Scotland Yard's turns 3, 8, 13 and 18, and
   Dracula's trail maturation — the hider opens every commitment since the
   last reveal. Every member then checks the whole path for legality
   against the public transport record, and checks that every capture
   answer was truthful.

A lie is detected within one reveal window and the game is awarded against
the liar. The upgrade that prevents rather than detects is a zero-knowledge
proof per move that the new position is in the neighbour set of the old one
(a CDS OR-proof over the neighbourhood, which the survey already cites
under sigma protocols). That construction belongs in `guides/` and does not
exist yet.

## Fog of War

Baize computes per-cell per-player visibility from the full map by vision
range. Under MLS no party holds the full map, but the binding still works,
because the two halves separate:

- **What is where** is secret: the map is a profile 3 deck with one card per
  cell, and unexplored cells are undealt positions.
- **Who can see what** is public: vision range over public unit positions
  is a deterministic function every member computes identically. Revealing
  what a unit can now see is a public deal of those positions.

So fog over hidden *terrain* needs no new construction. Fog over a hidden
*unit's* vision is the hidden-movement problem above.

## Inverted Deal: the One Real Gap

`hanabi` declares `hand` as `{private: others}` — each player sees every
hand but their own, and `clue` shows a card to one player. Profile 3 cannot
express either:

- A private deal gives the card to exactly one recipient, who withholds its
  share. Here the one party that must *not* read the card is its holder.
- Dealing the same position privately twice is forbidden by the profile's
  check 4, and for a good reason: the union of the shares published across
  two private deals lets every member read the card.

The construction that would work is a deal to a *set* of recipients: every
participant outside the set publishes its share in the group state, and the
members of the set exchange their shares privately among themselves. The
holder then lacks exactly one share and the others lack none. The delivery
mechanism already exists — `guides/building-blocks.md` defines private
delivery as `SafeEncryptWithLabel` to a participant's run key, and the
secure sum profile uses it — so this is a profile change, not a component
change and not a game-definition change. Three shipped games need it:
`hanabi`, `clue` and `uno`.

`clue` needs the same thing and more. Its `disprove` phase has a player
privately show one matching card to the suggester alone — the game
definition says so: *"a player who holds a matching card must show exactly
one"*, and *"only the suggester sees the shown card"*. That is a position
already dealt privately to its holder being dealt privately to a second
recipient, which is what check 4 forbids. Beyond delivery, a sound version
also wants three proofs: that the shown card is one the holder really holds,
that it matches the suggestion, and — when a player shows nothing — that it
holds none of the three named cards, which is a proof of non-possession.

Clue is still playable with the specified profiles, by the rule of the
sealed-state class above: hands open at the end, an accusation is checked
against the envelope, and a player who lied about disproving is caught then
and loses. Detection, not prevention, and the private delivery of the shown
card still needs the deal-to-a-set extension.

`uno`'s `wild_draw_four_challenge_verification` is the same shape, one step
weaker: the challenged hand must be shown to the challenger alone.
Revealing it publicly is a small rule deviation that the specified profiles
support today; showing it to one player, or proving in zero knowledge that
no card matched, is not.

## Ordering and Races

MLS gives a total order on Commits, but the DS chooses it and the DS is
untrusted. So "who was first" is not a property this binding provides.

- **Mahjong's `resolve_claims`** survives anyway, because the game's own
  rules break ties: ron beats pon beats chi, and seat order from the
  discarder settles the rest. Collect every claim raised inside the window,
  then resolve by rule. No timing oracle is needed.
- **Uno's jump-in** is genuinely first-to-act, and has no answer here.

Competing Commits are the other cost: when several members commit at once,
all but one are lost and must be resent. randomness §"Duties in an MLS
Group" suggests drawing a duty order to reduce the collisions, and notes
that the order is a performance measure and never a security one.

## Membership and the Life of a Run

A run pins its participants' leaf indices and signature keys at the epoch it
opened in (core §Opening a Run), which has consequences a seat model does
not:

- A player removed from the group mid-run kills every run it participates
  in: the run aborts and the departed player is blamed.
- Profile 3 needs every participant's decryption share for every deal. A
  player who stops answering blocks the hand. The deal draft's Open Issue 1
  is the threshold joint key that would let play continue without it.
- Leaf indices are reused after a removal, which is why the run records the
  signature key at open. A new member taking over a removed player's leaf
  cannot commit in its place.

For a game in one sitting this is fine. For a poker table where players sit
out, fold and leave mid-hand, it is not — see below.

## State Size

Run state lives in the `app_data_dictionary` of the GroupContext. Every
member holds it, and every Commit covers it.

The deal draft sizes a 52-card deck across six participants at about 60 kB
of shuffles. Baize caps a deck at 256 cards (`MAX_DECK_SIZE`) and the
profile at 1024, so nothing in the catalogue is out of range, but the
heaviest tables are heavy: mahjong's 136-tile wall across four players, and
scrabble's 100 tiles, each re-run on every reshuffle. Core Open Issue 4
asks whether large groups should keep only a hash in the GroupContext.

Perfect-information games cost nothing: 24 of the 64 definitions declare an
empty `server_only`, and for those an MLS group is a pure sequencer with no
component enabled.

## What Needs a Trusted Server

Three things, and only three. Each is scoped as narrowly as the evidence
allows: in every case the *game* binds, and it is a specific service around
it that does not.

**1. Clocks faster than correspondence.** `time_control` with `seconds` and
`increment` needs continuously attributable elapsed time per move. The core
draft offers deadlines, a local-clock margin, and signed time proofs from
drand or Roughtime for aborts — good enough for turn timeouts and claim
windows, far too coarse for blitz or bullet. Chess itself is a
zero-authority game; only its tournament clock needs a trusted timekeeper.

**2. First-to-act races.** Uno's jump-in asks which of two players acted
first. Commit order answers with the DS's preference, which is not a fair
answer. Mahjong escapes because its rules resolve ties without timing; a
rule that genuinely means "fastest hand wins" cannot be run zero-trust and
should be declared server-only.

**3. Poker for money where players leave mid-hand.** Profile 3 aborts the
hand and blames the player who stopped. That is the right answer for a
friendly game and the wrong one for a cash table, where an abort after the
flop has a price. Until the threshold joint key of deal Open Issue 1 exists,
a cash table needs a trusted dealer — or a stake that the abort rules can
settle, which is outside this schema.

Everything else in the catalogue binds. Where it binds by detection rather
than prevention, the section above says so.

## Limitations of This Binding

- **`trust_mode` cannot express the result.** It is one string per game,
  `trusted_server` or `mental_poker`. Real games need several services at
  once: settlers-of-catan wants a beacon for the dice *and* a deal for the
  development cards; mahjong wants a deal for the wall *and* deadline
  semantics for claims. The binding needs each `server_only` entry to name
  its own service and parameters.
- **`server_only` conflates three things** — randomness, hidden state, and
  deterministic computation the server happens to do. Class 1 above is a
  third of the entries and needs no trust at all.
- **Baize's own crypto is not this.** `engine/src/mental_poker.rs` is SRA
  commutative encryption with a hash chain and no shuffle proofs. The deal
  draft's Security Considerations describe that exact design as the
  "cheaper variant" it declines to specify, including the quadratic-residue
  encoding it requires. The two are not interoperable, and profile 3
  rejects a bad shuffle when it is made rather than after the hand.
- **Confidentiality from the DS** requires the group to send Commits and
  proposals as `PrivateMessage`. A group that uses `PublicMessage` exposes
  every run, and therefore every result, to the delivery service.
