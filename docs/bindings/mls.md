# Baize — Optional Binding: MLS Zero-Trust Services

This document describes how the Tier 3 authority declaration maps onto an
MLS group that runs the serverless zero-trust services. This binding is
optional — the game schema is transport-independent.

`jmap-scene.md` binds the **view**. This document binds the
**trust provider**. The two are independent: a table can use either, both, or
neither.

It tracks `draft-atwood-mls-zero-trust-services` (mls-zero-trust-services
repository, revision `996d8a6`), which specifies three MLS application
components and five profiles of one of them. The sections this binding
leans on:

- **Serverless Zero-Trust Services** — the trust model, and what the
  Delivery Service can still do to a group that uses it.
- **The Commit-Reveal Service** — the component behind public randomness,
  and **Randomness Services** above it: beacon, uniform integers,
  shuffles, public sortition.
- **The Public Key Run Component** — the component the five profiles are
  profiles of.
- **Secure Sum**, **Boardroom Ballot**, **Anonymous Veto** — profiles 1,
  2 and 4. Needed by `red-black`, `the-resistance` and `werewolf`.
- **Shuffle and Deal** — profile 3, and the one this binding asks the most
  of.
- **Hidden Audience** — profile 5, secret roles and hidden audiences.
  Written for `the-resistance`, `werewolf` and Avalon's Merlin.
- **The Standing Value Component** — a value a member keeps across epochs.
  Written for `power-grid`, `modern-art`, `settlers-of-catan`,
  `ticket-to-ride` and `mafia-de-cuba`.
- `guides/` — constructions not specified in the draft, catalogued in
  `guides/README.md`.

Section references below are to that draft and are given as `§Name`.
Where a guide and the draft differ, the draft wins. `emls-zero-trust`
implements the commit-reveal and public key run components and profiles 1
through 4 in Rust. The deal profile's except kind and pass round, all of
profile 5, and the standing value component are specified and checked
against the Python reference in that repository's `ref/`, and are not
implemented in Rust yet.

## Why This Binding Exists

`docs/design.md` states that the authority declaration "tells *any trust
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
| Spectator | Group member that is not a participant | Gets every result, guaranteed nothing (§Security Considerations) |
| Move sequencing | Commit order | The DS orders Commits; see "Ordering and Races" |
| Event log (BLAKE3 chain) | Epoch chain | Redundant under MLS; keep it for replay, not for integrity |
| `server_only` entry | A component, or nothing | See "Services Per Operation" |
| Hidden-state vault | Profile 3 run state in the GroupContext | No party holds plaintext |
| `request_random` → `RandomResult` | Commit-reveal run + `RunOutput` | §Uniform Integers |
| `welcome.randomness_commitment` | The opener's commitment at run open | One per room, not per value; see §2 below |
| `randomness_reveal` | The reveal phase | A single party's reveal, not a quorum's |
| Claim window timeout | Run deadline + abort with blame | §Aborting a Run |
| `timeout_result` | What a post-seal abort means | The draft requires the application to define this |
| Time control (docs/design.md item 9, not yet in the schema) | — | No construction; see "What Needs a Trusted Server" |

## Visibility Is the Hinge

In trusted-server mode the server holds all state and filters per
recipient. **An MLS group has no filter**: every member reads everything in
the GroupContext. So each visibility form becomes a distinct cryptographic
obligation, and the schema already distinguishes very nearly the right set.
Across the 78 game definitions:

| `zones[*].visibility` | Count | MLS binding |
|---|---|---|
| `public` | 293 | Group state. No component. |
| `hidden` | 49 | Profile 3 positions that are never dealt. |
| `{private: owner}` | 54 | Profile 3 private deal to the owner's leaf index. |
| `{private: <a named role>}` | 10 | Profile 3 private deal to that leaf — sometimes. |
| `{private: others}` | 2 | Profile 3 deal to all but one. See "Deal to a Set". |

Two of those rows need qualifying, and both qualifications came out of
games added to probe them.

`hidden` covers two different things, and the schema does not
distinguish them. In most games it is a shared deck that belongs to
nobody, which is a set of undealt positions and maps cleanly. Two zones
are per-player, and those split. `skip-bo`'s stockpile and `dominion`'s
draw pile really are hidden from their own owner, and Skip-Bo's maps
anyway: thirty undealt positions in one player's region, each privately
dealt to its owner as it is turned up. Dominion's does not, and the hiding
is not why. Its pile is *re-shuffled by its owner, from their own public
discard, several times a game*, which is a set of positions going from
dealt back to undealt and being re-randomised. A deal round has no
operation that moves a position backwards.

Two more used to sit here and no longer do. `diplomacy`'s order box and
`hearts`' passing staging were declared `hidden` and meant
`{private: owner}` — a player certainly knows the orders they wrote and
the cards they chose to pass — and both have since been corrected in the
definitions. They are recorded because a survey that silently drops what
it found cannot be checked against the corpus it surveyed.

`{private: <a named role>}` covers three unlike things. Five of the ten
name a seat and nothing more: Dracula's location in `fury-of-dracula`, the
master's rule in `zendo`, the codemaker's code in `mastermind`, Mr X's
position in `scotland-yard`, and the Alliance's supporter stack in `root`.
A private deal to that leaf index covers them.
Four name an audience that the game's own hidden state picks out —
`{private: spies}` and `{private: merlin}` in `the-resistance`,
`{private: werewolves}` twice in `werewolf` — where which seats those are
follows from the role deal and must stay secret. A deal to a set of leaf
indices is not enough: the set itself has to be hidden, which is strictly
harder. **Now specified**, as profile 5, and it turned out to need no new
cryptographic assumption. Rather than deliver to a hidden set, the deal
hands every player a key along with their role, arranged so that the
players who must find each other are dealt the same key; everyone then
publishes one indistinguishable AEAD tag under the key they hold, and
whose tags a player can open is their audience. `{private: merlin}` falls
out of the same mechanism, because a card carries a key to read with and a
key to write under: Merlin reads the spies and nobody reads Merlin. The tenth is `mafia-de-cuba`'s
`{private: holder}`, whose audience is whoever is holding the box right
now, so it moves from player to player as the box does. Each player
therefore learns the running total of every take before theirs and nothing
about how it was divided, which is a deliberate and quite specific leak
that a static recipient set cannot express.

One consequence of that gap is now closed on the engine side, which is
worth recording because it changes what a transport has to deliver. A zone
private to a group is served to nobody, and the engine now withholds its
cardinality as well. An engine that cannot say who the audience is has no
basis for telling the rest of the table how large the zone is, and for two
of these zones the size is the secret: the box holds the running total of
every take, and `werewolf`'s `night_target` differs between no victim and
one by exactly the fact that the pack has acted. So what a transport must
now deliver for a group-private zone is the contents *and* the count, to
the audience and to nobody else — which is what profile 5 already does,
since an AEAD tag a player cannot open tells them nothing about how many
components the plaintext describes.

So 397 of 408 zone declarations mapped onto a specified profile as they
stood, and the eleven that did not were of five kinds: two inverted deals,
four secret audiences, one audience that travels with a component, one
pile its owner reshuffles, and three quantities that must change in
secret (below). Six of those eleven are now specified — the two inverted
deals by the deal profile's except kind, the four secret audiences by
profile 5 — which leaves five: `mafia-de-cuba`'s travelling audience,
`dominion`'s owner-reshuffled pile, and the three secret quantities.

That remains the headline result of this binding, and the closing of six
of the eleven sharpens rather than softens it: the visibility model was
already close to the right shape, and where it fell short it fell short
in a few related ways rather than many unrelated ones — related closely
enough that two additions covered six of them, and that both additions
were arrangements of the existing construction rather than new
cryptography.

These counts are only as good as the declarations, and an audit of all
seventy-seven definitions found that they had not been. The next section
is what it turned up.

The counts are per zone declaration. One game can still need a construction
its zones do not name: `clue`'s hands are `{private: owner}`, but its
`disprove` phase shows a card to one other player, which is the inverted
deal again. `coup`'s are too, and its challenge returns a revealed card to
the hidden deck to be dealt again, which the deal profile forbids for the
same reason. `love-letter`'s Baron compares two private hands and publishes
only which was lower, which is not a deal at all.

The cost is that the mapping is not free. Every `private` or `hidden` zone
becomes a profile 3 run with real bytes in the GroupContext — this is not a
transport swap, it is cryptography per zone.

## What the Audit Found

Two definitions were found to have had their hidden scoring simplified out
— Settlers of Catan's development cards, Ticket to Ride's destination
tickets — which raised the obvious question about the other seventy-five.
All of them were then checked. Four faults, in three classes.

**Hidden state missing entirely (2 games).** `stratego` declared
`information: imperfect` and had **no non-public zone at all**: the piece
ranks lived in a note and in one `server_only` string. As filtered by the
engine it was a perfect-information game, with every rank visible to both
players. `risk` likewise declared imperfect information with nothing
hidden, having no territory cards at all — the one piece of hidden
information Risk has.

Both are fixed. Stratego's ranks are now a per-player `army` zone, private
to its owner: the board says *where* a piece stands and the army says
*what* it is. That is the right model for the binding too — a commitment
to the assignment at setup, one entry opened per combat, audited at the
end — and it means the hiding no longer depends on anything the engine
ignores. Risk gains a hidden card deck and private hands, which puts it in
the hidden-increment family: a trade is public, and holding the cards was
the secret.

**`hidden` used where `{private: x}` was meant (4 games).** `mastermind`'s
secret code, `scotland-yard`'s Mr X position, `diplomacy`'s order box and
`hearts`' passing staging were all declared `hidden`. In this model
`hidden` means *no player* holds it, and in two of the four that is also a
gameplay bug: the codemaker could not see the code they set, and Mr X could
not see where Mr X was.

For this binding the distinction is the whole thing. `hidden` maps to
positions that are never dealt and need no delivery to anybody.
`{private: x}` maps to a private deal to x's leaf index, and to a
commitment x must later open. An implementer reading the wrong one builds
the wrong protocol. All four are fixed, and
`python/tests/test_declaration_audit.py` now fails any game that declares
imperfect information with nothing hidden in its zones, and any zone
private to a role that is neither structural nor a declared seat.

`hearts` turns out to belong in the deal-to-a-set table as well: the three
cards a player chooses are private to them, then become private to the
recipient while the passer still knows them. That is Sushi Go's hand pass,
in a game that shipped long before.

**Hidden state the zone model cannot carry (1 game).** `mahjong` declared
its `melds` zone public and noted that a concealed kan sat there face down.
Components do carry `facing`, and `transition.rs` flips it, but
`visibility.rs` never reads it: redaction is per zone only, so a face-down
component in a public zone was visible to everyone in the filtered state.
The same blind spot is why Stratego's ranks had nowhere to go in the first
place.

The fix is in the definition, not the engine. Making redaction depend on
`facing` would mean a per-component visibility layer in both engines, in
the wire format, in the client and in the shared vectors, to serve exactly
one group of four tiles — and it would put secrecy in a field that any
transition may flip. The kan now has its own per-player zone private to its
owner, the schema says in as many words that `facing` is display and rule
state and never secrecy, and an engine test asserts that a face-down
component in a public zone is still visible to everyone, so that the
decision is pinned where someone would otherwise re-derive it as a bug.

**Reveals are prose, not declarations.** The schema has
`visibility_transitions`, both engines implement it, the client types it —
and before this audit **no definition used it**. So the moment at which
sealed state is opened, which is exactly what this binding needs to know,
was recorded nowhere a machine could read. Bridge's dummy is now declared,
because it happens at a phase boundary, which is all either engine
supports: both match on the phase being entered and ignore the schema's
`trigger` field entirely. Scotland Yard's reveals on turns 3, 8, 13 and 18
therefore still cannot be declared.

`trigger` is now documented as a note and nothing more, and a transition
with no phase is rejected at parse time by both engines instead of silently
never firing. The alternative — evaluating `trigger` as a condition — was
rejected on a parity ground that matters more here than the lost
expressiveness: the Rust engine embeds a full CEL interpreter and the
Python engine a hand-written subset of it, so a condition the one accepts
and the other does not would show two clients different states. An
expressiveness gap that is written down is safer than a divergence that is
not, and a scheduled reveal remains the one thing in this schema that the
binding wants and cannot read.

**What this means for the numbers above.** They moved: the audit converted
five `hidden` declarations into private ones and added four zones. More
importantly, a tally over declarations is only worth what the declarations
are worth, and the way to keep them worth something is to check them
against each other rather than against prose. That is what the audit test
does.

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

### 2. Public randomness → commit-reveal

(§The Commit-Reveal Service, §Randomness Services)

`roll_dice`, `roll(dice)`, `roll(2d6)`, `roll(casting_sticks)`,
`roll_intercept`, `roll_dice(attack|defend|die|d6)`,
`distribute_resources(roll_result)`.

A run with `max_value_length` 0 is a beacon. Draw integers by rejection
sampling with an application label, as §Uniform Integers specifies, and
never reuse a label.

Two rounds of Commits per roll. For a game that rolls every turn
(backgammon, yahtzee, pig, snakes-and-ladders) that is the dominant cost of
play, and it is irreducible: §"Why the MLS Exporter Is Not Enough" shows
that a value any one party derives alone is unpredictable but not
fair.

**What the server already does, and where it stops.** The trusted-server
transport now commits to its randomness too (docs/design.md decision 8): one
32-byte seed per room, committed in `welcome` before any player acts, every
value derived from that seed and a draw counter, and the seed revealed when
the game finishes. That is a commit-reveal run with a quorum of one. It
removes exactly the attack a single party can mount against itself — rolling
again after seeing the result — and leaves the one it cannot: the opener
drew the seed alone and could have drawn many before publishing one.

So the two are the same shape at different quorums, which is why the
commitment is one per room rather than one per value. A per-room seed is
sound for a sole committer, because there is no other party whose
contribution has to arrive before each value; a public key run cannot do
that, since a participant who learned the seed would know every future
value. Moving a game from the server to a group therefore changes the
cadence, not the wire shape a client already understands: `commitment` and
`draw` on a result stay meaningful, and `randomness_reveal` becomes the
group's reveal round rather than one host's.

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
   as §Commit Phase requires. The transport or power it used is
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

## Deal to a Set: Now Specified

Seven games want the same thing from seven directions, and no specified
profile provided it. Two kinds of target and one round were added to
the deal profile to close this; this section is kept as the reasoning that led
there, with what the draft now says marked at the end of each part.

| Game | What it wants | Why a private deal cannot do it |
|---|---|---|
| `hanabi` | A hand visible to everyone but its holder | The one party that must not read the card is the one a private deal gives it to |
| `indian-poker` | The same, with betting instead of cooperation | As above, and the holder must stay in the dark until the showdown |
| `clue` | A held card shown to one other player | A second private deal of a position already dealt privately |
| `coup` | A revealed card returned to the deck and dealt again | As above: the position is dealt privately twice |
| `sushi-go` | A whole hand passed to the next player | As above, every turn, for every card in the hand |
| `hearts` | Three chosen cards passed to one other player | As above, three cards per hand, found by the declaration audit |
| `uno` | A challenged hand shown to the challenger alone | As above, and only on challenge |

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
change and not a game-definition change. It is also the single highest-value
change on this list, by the count in the table above.

**Specified.** The deal profile's `to_all_but_one` target kind does exactly
this, by the cheaper of two arrangements: the excluded participant publishes
its own share in the clear, which tells it nothing it did not hold, and the
complement seals its shares under one exclusion key rather than exchanging
them pairwise. The draft also argues the necessity, which this section
asserted without proof: the excluded participant is a member, it reads
everything the group state holds, and it can always compute its own share,
so no arrangement of public values can keep a card from it. The channel is
not an implementation convenience. It is the only thing that makes the deal
possible.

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

`coup` adds a wrinkle the others do not have. A challenged player reveals
one named card in public, proving they held it, and then *returns it to the
hidden deck, shuffles, and is dealt a replacement*. The reveal is the easy
half. The return is a position going from dealt-privately back to undealt,
which a deal round has no operation for: a profile that only ever moves
positions from undealt to dealt cannot put one back. `dominion`'s reshuffle
is the same operation at the scale of a whole pile.

`sushi-go` is the cheapest demonstration in the catalog. Every turn, every
player's remaining hand goes to the next player, so a card that was private
to one player becomes private to the next while the first still knows
exactly what it was. There is no proof obligation and no challenge: it is
the delivery problem on its own, with nothing else in the way.

**Specified, and cheaper than this section guessed.** A pass needs no deal
at all. Every share but the holder's is already public from the round that
dealt the card, so the holder sends the one share the new reader lacks and
sends it to that reader alone: one HPKE ciphertext, no new key, no
re-encryption proof. The phrase this section used — "the first still knows
exactly what it was" — turns out to be the defining property rather than an
aside. A pass adds a reader; it cannot move a card, because the passer
computed a share and cannot be made to forget it. Hearts and Sushi Go want
precisely that. A game that needs the giver to forget is not expressible,
and the draft says so rather than leaving it to be discovered.

Of the seven, five are now specified: `hanabi` and `indian-poker` by
`to_all_but_one`, `hearts` and `sushi-go` by the pass, and `clue`'s and
`uno`'s private showing by the pass as well, since both are a held card
reaching one more reader. What stays open is `coup`: returning a position to
the deck and dealing it again, which is open issue 4 under §Open Issues,
*Shuffle and deal*, and the same operation `dominion`'s reshuffle needs.

## Hidden Quantities and Secret Increments

Three zones hold a quantity that only its owner may read: `power-grid`'s
Elektro, `modern-art`'s money, and `mafia-de-cuba`'s stash of diamonds.
Nothing in the specified profiles holds a value that lives longer than one
run, so all three are unmapped. But they are not equally hard, and the
distinction is the useful part.

**A hidden total with public increments** is the easy case, and both money
counters are it. Every change to a Power Grid balance is a bid everyone
heard or a payout from a published table; the same in Modern Art. Commit to
the balance additively — a Pedersen commitment, `C = g^v · h^r` — and any
member applies a public delta `d` as `C · g^d`. The owner need not act, no
proof is required, and the running total stays secret because the blinding
factor does. This is one paragraph of construction over the group that the
ballot profile's homomorphic tally already assumes.

**A hidden total with secret increments** is the real problem, and it needs
a proof per increment because nothing else can catch a player who adds more
than the rules allow. Three games in the catalogue ask for it:

| Game | The secret increment | What bounds it |
|---|---|---|
| `settlers-of-catan` | A development card is worth 0 or 1 victory points, and buying one is public while what it is is not | Each increment is a member of `{0, 1}`, so an OR proof over two ciphertexts |
| `ticket-to-ride` | A destination ticket adds or **subtracts** its value at the end, and was secret all game | Each increment is `±v` for a `v` in the published ticket deck, and the sign is a predicate over the public route graph |
| `mafia-de-cuba` | Each player takes any number of diamonds from a box in secret | The takes are non-negative and **sum to a public total**, which is a secure sum run backwards: the aggregate is the thing already known and the parts are the secret |

Ticket to Ride is the one to design against, because its increment is
*signed*. A hidden holding is not a hidden lead: a player sitting on three
unfinished tickets is about to lose twenty points. So the natural
construction is not "prove you added a legal amount" but "prove the amount
you added is the one the public route graph implies", which is a proof
about a committed value against state every member already holds.

Mafia de Cuba is the cheapest to verify and the most surprising. The sum of
the commitments to every stash must equal the commitment to a public
number, which falls straight out of additive homomorphism with no
interaction at all: multiply the commitments together and check the
product. Each player separately proves their own take is non-negative and
no larger than what the box held. The deduction the game is made of —
working out how a known total could have been divided — is exactly the
information the construction is designed to leave on the table.

**What this needs that did not exist.** Every specified profile is
one-shot: a run opens, a few rounds happen, a result comes out, the run
completes and is forgotten. A hidden balance is standing state — one
committed value per member, surviving many runs, updated many times, each
update carrying a proof that it was legal, and opened once at the end with
a proof that the total is the sum of what went in. That is not a variant of
a profile.

**Specified**, as a third component rather than a fifth profile, and this
document was wrong about where it would hang: not the run `extensions`
field. A run that held standing state would have to stay open for as long
as the state lasts, and a run that never closes never has a result and
never has anybody to blame, so it is not a run at all.

The construction is the one guessed at above, with one addition that pays
for most of it. Because the commitment starts at zero and only ever moves
by a member of a declared set, and the number of moves is public, the total
is bounded by induction — so there is **no range proof anywhere**, and
none of the non-negativity proofs this section assumed Mafia de Cuba would
need. The same bound is what a member who leaves without opening forfeits,
which is the only departure rule a group can actually compute.

Two of the three guesses above survived checking and one did not. Power
Grid and Modern Art are as cheap as claimed: a public increment needs no
proof and no act by the owner. Mafia de Cuba is as cheap as claimed: the
commitments add, so the group checks the takes against the public
shortfall without opening any one of them. Ticket to Ride is *not* the
hard case this section called it — a signed declared set `{-12, -8, +8,
+12}` is one proof of partial knowledge like any other, and keeping it as
one signed value rather than separate credit and debit totals is what hides
how many tickets a player failed, since the update count is public either
way.

Catan needed one thing more, and it is now specified too. A set-membership
proof says the increment was legal; it does not say it was the increment
the dealt card is worth, so a player who drew a knight could still claim
the victory point. The `card_increment` operation binds them, and it needs
nothing either document did not already have.

It turns on a fact about the deal that was sitting there unused. For a
position dealt to one participant, **every decryption share but that
participant's is already public** — so `X = B` minus those shares is a
public element, and the card at that position is `k` exactly when the
owner's own share is `X - M_k`. "My card is k" is therefore a statement
about the owner's run key, and "my increment is what card k is worth" is a
statement about the commitment. Each branch of the proof is their
conjunction, and the proof is their disjunction over the deck.

What makes it sound is that the run key is already pinned: `Yq` fixes
`yq`, so `yq·A` is a fixed element, so `X - M_k` holds for exactly one `k`.
A player can complete a branch only for the card it actually holds, and
that branch forces the increment to what the declared table says the card
is worth.

So Catan's hidden victory points are **prevention, not detection**, and the
card need never be shown at all — the owner's own share stays unpublished
while the increment is proved. That is the one place in this whole mapping
where a game got a strictly better answer than the fallback this document
had assumed for it.

It is also the item on this list with the widest use outside games: a
private balance with public auditability is mutual credit, splitting a
bill, a prediction market, a per-member compute or carbon budget, and a
salary band. The ballot and the deal are both narrower than that.

**What it does not need.** It does not need a schema change. A secret
increment is either the contents of a private zone — Catan's development
cards, Ticket to Ride's tickets — or a private counter, which the schema
has allowed since Power Grid was written. What has to be said about it is
what the quantity may legally become, and that is a predicate over game
state, which is what `rules[*].constraint` is for. All three games state
their rule as a constraint rather than as prose, and
`python/tests/test_trust_shapes.py` fails if one of them is ever downgraded
to a note.

### What the Engine Was Doing Meanwhile

Checking this schema's visibility model against Ludii's — which separates
hiding *what* occupies a site from hiding *how many* things are there, as an
independent `Count` attribute — turned up a live leak in our own engine, and
it was in exactly these three games.

`redacted_zone` cloned a counter's value through unchanged. A counter holds
nothing but its value, so a `counter` zone declared `{private: owner}` was
**not private at all**: `power-grid`'s Elektro, `modern-art`'s money and
`mafia-de-cuba`'s stash were published to every opponent, each in a
definition that says in its own note that nobody else may read it. The
cryptography for all three was specified before the engine stopped leaking
them, which is its own small lesson about where to look for bugs.

Fixed: a counter's value is now optional and redaction drops it, in the Rust
engine, the Python package and the client types, with a `{private: owner}`
counter added to the shared fixture so the case is pinned.

**The sweep behind it.** Of 109 non-public zones in the catalogue, three are
counters — all three were leaking, all three are fixed. Among the 88
non-public sets and ordered stacks, exactly one needs its *cardinality*
hidden: `mafia-de-cuba`'s `box`, where the number of diamonds left is the
running total of every take before yours. Every other candidate turned out
to be a count that is public by design, and the definitions say so in their
own notes — `pit`'s offer ("the other players see the count and not the
cards"), `love-letter`'s deck ("counting what has been played is most of the
skill"), Catan's development deck, Ticket to Ride's destination deck.

One zone in one game does not earn new schema vocabulary, so there is no
`hide_count`. It is also the wrong fix: `box` is declared
`{private: holder}`, and `holder` is not `owner`, not `others` and not a
seat, so the model cannot resolve it and the zone is hidden from everyone
*including* the holder who should read it. The real fix is a travelling
audience, which is the same gap profile 5 leaves open for this game. Both or
neither.

## Ordering and Races

MLS gives a total order on Commits, but the DS chooses it and the DS is
untrusted. So "who was first" is not a property this binding provides.

- **Mahjong's `resolve_claims`** survives anyway, because the game's own
  rules break ties: ron beats pon beats chi, and seat order from the
  discarder settles the rest. Collect every claim raised inside the window,
  then resolve by rule. No timing oracle is needed.
- **Uno's jump-in** is genuinely first-to-act, and has no answer here.

Competing Commits are the other cost: when several members commit at once,
all but one are lost and must be resent. §"Duties in an MLS
Group" suggests drawing a duty order to reduce the collisions, and notes
that the order is a performance measure and never a security one.

## Membership and the Life of a Run

A run pins its participants' leaf indices and signature keys at the epoch it
opened in (§Opening a Run), which has consequences a seat model does not:

- A player removed from the group mid-run kills every run it participates
  in: the run aborts and the departed player is blamed.
- Profile 3 needs every participant's decryption share for every deal. A
  player who stops answering blocks the hand. Open issue 1 under
  §Open Issues, *Shuffle and deal*, is the threshold joint key that would
  let play continue without it.
- Leaf indices are reused after a removal, which is why the run records the
  signature key at open. A new member taking over a removed player's leaf
  cannot commit in its place.

For a game in one sitting this is fine. For a poker table where players sit
out, fold and leave mid-hand, it is not — see below.

## State Size

Run state lives in the `app_data_dictionary` of the GroupContext. Every
member holds it, and every Commit covers it.

The deal profile sizes a 52-card deck across six participants at about 60 kB
of shuffles. Baize caps a deck at 256 cards (`MAX_DECK_SIZE`) and the
profile at 1024, so nothing in the catalogue is out of range, but the
heaviest tables are heavy: mahjong's 136-tile wall across four players, and
scrabble's 100 tiles, each re-run on every reshuffle. Core Open Issue 4
asks whether large groups should keep only a hash in the GroupContext.

Perfect-information games cost nothing: 24 of the 77 definitions declare an
empty `server_only`, and for those an MLS group is a pure sequencer with no
component enabled.

## What Needs a Trusted Server

Three things, and only three. Each is scoped as narrowly as the evidence
allows: in every case the *game* binds, and it is a specific service around
it that does not.

**1. Clocks faster than correspondence.** No definition declares a time
control and the schema has no field for one; this is a gap against
docs/design.md item 9, which plans a declared `time_control` type and settles
the question by giving the server the clock ("Server owns clock state and
enforcement"). A clock needs continuously attributable elapsed time per
move. The draft offers deadlines, a local-clock margin, and signed
time proofs from drand or Roughtime for aborts — good enough for turn
timeouts and claim windows, far too coarse for blitz or bullet. Chess
itself is a zero-authority game; only its tournament clock needs a trusted
timekeeper.

**2. First-to-act races.** Three definitions open a claim window, and the
window itself is not the problem: `mahjong` ranks ron over kan over pon
over chi and breaks what remains by seat, so its rules resolve every tie
without consulting arrival time. `cheat` and `coup` leave one tie each that
rank cannot break — two players calling a bluff at the same moment, where
it matters which of them called, because the caller takes the pile or loses
the influence. Commit order answers with the DS's preference, which is not
a fair answer; a seat-order tie-break would be, and is a rule change rather
than a protocol. (Uno is widely played with a jump-in, which would be a
genuine race; this catalogue's `uno` has no trigger and no claim window, so
it binds as declared.) A rule that genuinely means "fastest hand wins"
cannot be run zero-trust and should be declared server-only.

`pit` is in the catalogue for this reason and no other. Its deal needs
nothing unusual, and everything after the deal is a race: offers match
first-come-first-served among players all calling at once, and the round
goes to whoever rang the bell first. There is no construction to reach for,
because the rule being enforced is about arrival time and the carrier
chooses arrival time. A fair-exchange protocol would make a matched trade
atomic, which is worth having, and the group would still have no honest
answer to who got matched with whom. `modern-art` contains the same problem
in one of its five auctions: the open auction is a free-for-all, and its
other four are turn-based and bind without trouble. Those two games mark
the boundary deliberately rather than by omission.

**3. Poker for money where players leave mid-hand.** Profile 3 aborts the
hand and blames the player who stopped. That is the right answer for a
friendly game and the wrong one for a cash table, where an abort after the
flop has a price. Until the threshold joint key of open issue 1 under §Open
Issues, *Shuffle and deal*, exists, a cash table needs a trusted dealer — or a stake that the abort rules can
settle, which is outside this schema.

Everything else in the catalogue binds. Where it binds by detection rather
than prevention, the section above says so.

## Which Games Exercise Which Service

The first pass over this mapping turned up a hole on the baize side rather
than the MLS side. Of the sixty-four definitions the catalogue then held,
**not one involved a vote, a hidden role, or an aggregate of secret
inputs**. Three of the five specified services therefore had no game at all:

| Service | Games before | Games now |
|---|---|---|
| Commit-reveal, for public randomness | 10 | 10 |
| Commit-reveal, for a simultaneous choice | 9 | 15 |
| Profile 3, shuffle and deal | 23 | 34 |
| Profile 1, secure sum | **0** | 1 |
| Profile 2, boardroom ballot | **0** | 2 |
| Profile 4, anonymous veto | **0** | 1 |
| A committed quantity (no profile) | 1 | 3 |

Counted by what a game's `server_only` entries and phases ask for: a dice
roll or a random draw, a phase marked `simultaneous`, a shuffle or a deal,
a counter or track that is not public. The ballot and veto rows are
`the-resistance`'s mission and `werewolf`'s lynch vote, and the secure sum
row is `red-black`. The last row has no profile to point at, which is the
subject of "Hidden Quantities and Secret Increments" above; the one game
that always had it is `power-grid`.

A specification that claims to cover group decisions and showed no game making
one is a weaker argument than it needs to be. Thirteen games were added,
each for a shape nothing else in the catalogue asked for, and two existing
definitions had hidden scoring restored that had been simplified out of
them.

**`the-resistance`** is the one that pays for itself. A secret role deal is
profile 3's secret sortition — one card per seat, privately, from a deck
whose composition everyone knows. The team vote is a commit and reveal,
because the game depends on seeing who approved a failing team. The mission
is a boardroom ballot or an anonymous veto, because it depends on the count
and must never reveal who played fail. Three services, one small
definition, and the vote and the mission sitting side by side is the
clearest statement of why the ballot is not just a commit-reveal.

**`werewolf`** adds the hardest operation in the catalogue. `seer_look` is a
query against a zone private to someone else, whose answer goes to one
player alone and must provably be the truth about the card that was dealt.
A deal gives privacy; it does not give a proof that an answer *about* the
deal is honest. `clue`'s disprove is the same shape with a smaller answer,
and `love-letter`'s Priest is the smallest form of it.

**`red-black`** is the only game whose entire trust requirement is an
aggregate. Nothing is dealt, nothing is shuffled, and the single secret —
each player's colour — must stay secret after the round resolves, because
the payoff depends on the counts alone. A commit-reveal cannot do this: the
reveal publishes who chose what, which turns it into a different game. This
is what a secure sum is for, and it is the only game here that needs one.

**`cheat`** is the smallest selective reveal. A challenge opens exactly the
cards of the play that was challenged and leaves the rest of the pile
closed; opening the whole pile would hand both players a map of the game.

**`coup`** needs a card revealed, proven held, returned to the hidden deck,
and dealt again. **`dominion`** needs a deck per player, built from cards
everyone can see, whose order must be secret from everyone including its
owner. **`sushi-go`** needs a private hand handed on intact. All three are
the deal profile being asked to move positions in directions it does not
have.

**`love-letter`** asks for four different things from sixteen cards: a
predicate over a hidden hand answered yes or no (Guard), a card shown to
one other player (Priest), a comparison of two secret values that publishes
only which was larger (Baron), and a constraint over a hand nobody can
audit until the round ends (Countess). The Baron is the only place in the
catalogue where the natural operation is a comparison rather than a reveal,
which is worth knowing: `guides/equality-test.md` exists and the
greater-than case does not.

**`modern-art`** runs five auctions over a hidden *quantity* — money, as a
private counter, which `power-grid` had before it. Four of the five bind.
In both games every increment is public, so only the running total is
hidden; `mafia-de-cuba` was added for the harder case, and
`settlers-of-catan` and `ticket-to-ride` had their hidden scoring restored
for it. See "Hidden Quantities and Secret Increments". **`indian-poker`** gives the inverted deal a second game, so the
hardest gap no longer rests on one cooperative card game. **`zendo`** hides
a predicate rather than a token, and is only playable at all because the
rule is dealt from a published deck: an invented rule in natural language
is hidden state no commitment can usefully bind. **`pit`** is the boundary,
documented on purpose.

**`mafia-de-cuba`** is the only game whose secret is a quantity rather than
a card: each player takes any number of diamonds from a box, in secret,
and the takes are bounded only by a public sum. It also holds the one zone
whose audience travels with a component rather than sitting still.

**`settlers-of-catan`** and **`ticket-to-ride`** both had their hidden
scoring simplified away: the first had no development cards and a fully
public victory point counter, the second no destination tickets and a fully
public score. Restored, they give the secret-increment shape two games
whose rules everybody knows, which is worth more for an argument at the
IETF than one game nobody has played.

Each of these claims is asserted as a test in
`python/tests/test_trust_shapes.py`, so an edit that quietly turns a secret
ballot into a public vote, a per-player hidden deck into a private one, or a
declared constraint on a hidden quantity into a comment, fails there rather
than silently removing the only example of its kind.

## Limitations of This Binding

- **Nothing in the declaration names a service.** There was a
  `trust_mode`, one string per game, `trusted_server` or `mental_poker`; it
  has been deleted, nothing having read it. One string could not have
  carried the result anyway: settlers-of-catan's five `server_only` entries
  span public randomness, hidden state, a value secret until scoring, and
  one computation needing no trust at all. The binding needs each entry to
  name its own service and parameters, which is why this mapping is still
  prose rather than something a definition could be checked against.
- **`server_only` conflates three things** — randomness, hidden state, and
  deterministic computation the server happens to do. Class 1 above is a
  third of the entries and needs no trust at all.
- **Baize's own crypto is not this.** `engine/src/mental_poker.rs` is SRA
  commutative encryption with a hash chain and no shuffle proofs. The
  draft's §Security Considerations describes that exact design as the
  "cheaper variant" it declines to specify, including the quadratic-residue
  encoding it requires. The two are not interoperable, and profile 3
  rejects a bad shuffle when it is made rather than after the hand.
- **Confidentiality from the DS** requires the group to send Commits and
  proposals as `PrivateMessage`. A group that uses `PublicMessage` exposes
  every run, and therefore every result, to the delivery service.
