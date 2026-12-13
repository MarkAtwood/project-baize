# Baize — Prior Art Survey

Comprehensive assessment of existing systems, what they got right, and why
none of them solve the specific problem we're addressing.

## The Problem Nobody Solved

A declarative game description designed around the client/server trust
boundary: what can the client validate locally, what requires a server
round-trip, and how does the schema communicate this split?

## Systems Evaluated

### GDL (Game Description Language)

- **Origin**: Stanford. The AAAI General Game Playing competition was
  introduced by Genesereth, Love and Pell, *General Game Playing: Overview
  of the AAAI Competition*, AI Magazine 26(2), 2005. The language itself is
  specified separately, by Love, Hinrichs and Genesereth, *Game Description
  Language Specification*, Stanford Logic Group TR LG-2006-01 — cite the
  spec for the language and the AI Magazine paper for the competition, not
  the other way round.
- **Language**: Datalog (Prolog-like logic programming)
- **The later versions are Thielscher's, not Genesereth's.** GDL-II
  (Thielscher, *A General Game Description Language for Incomplete
  Information Games*, AAAI 2010) adds exactly two keywords: `sees` and
  `random`. GDL-III adds one more for introspection — proposed by
  Thielscher at ECAI 2016, with the epistemic treatment in
  *GDL-III: A Description Language for Epistemic General Game Playing*,
  IJCAI 2017.
- **Universality**: Proven universal for finite deterministic games (GDL-I), extended to stochastic and imperfect-information games (GDL-II, GDL-III).
- **Game coverage**: Any finite game can be expressed. Practically: ~150 games in the GGP repository.

**What they got right:**
- State as ground facts in a relational model
- `legal(Player, Move)` as a declarative predicate — the right abstraction
- `next(Fact)` for state transitions — pure functional
- GDL-II's `sees(Player, Percept)` — the direct ancestor of our visibility
  model, and the citation to engage with honestly (see below)
- Formal semantics: every game has unambiguous interpretation

**Why it's not enough:**
- Designed for AI reasoning, not human authoring or client/server architectures
- Datalog syntax is hostile to game designers
- No concept of "compile to client-side validator"
- No networking model, no transport, no real-time
- Evaluation is expensive (model checking) — not suitable for real-time client validation
- No component ontology — everything is raw predicates

**`sees` versus our visibility tiers — the comparison a reviewer will ask
for, stated against us.** `sees(?r, ?p)` is arbitrary Datalog over the
state: any player, any derived percept, any condition. Our
`public` / `hidden` / `{private: role}` is a label on a *zone*, evaluated
by a redaction function with no access to game logic. **GDL-II's model is
strictly more general than ours.** Anything we can express, `sees` can;
the reverse does not hold — a percept conditioned on the state ("you see
the card only if you paid for the look") is one `sees` clause and is not a
zone label at all. We did not generalise GDL-II. We *restricted* it, on
purpose, and the restriction is the whole contribution: a zone label is a
static, finite, enumerable claim about who reads what, so it can be
checked by a redaction function, audited by a test, and — the part that
matters here — **mapped to a cryptographic primitive**. Arbitrary Datalog
over hidden state cannot be, because deciding what a percept reveals is
undecidable in general.

The same restriction was arrived at independently, for unrelated reasons,
by Kovařík, Schmid, Burch, Bowling and Lisý in *Rethinking Formal Models
of Partially Observable Multiagent Decision Making* (arXiv:1906.11110),
whose factored-observation games — FOGs in v1, factored-observation
stochastic games (FOSGs) later — split each player's observation into a
**public** and a **private** component instead of using raw information
sets. They did it because public/private factoring is what makes
CFR-style subgame decomposition tractable; we did it because it is what
makes a zone declaration mappable to a protocol. That two unrelated
requirements force the same decomposition is the strongest external
support this schema's visibility model has, and it should be cited as
convergent evidence rather than as influence.

**References:**
- http://logic.stanford.edu/ggp/notes/gdl.html
- https://en.wikipedia.org/wiki/Game_Description_Language
- Thielscher, GDL-II, AAAI 2010: https://ojs.aaai.org/index.php/AAAI/article/view/7647
- Thielscher, GDL-III, IJCAI 2017: https://www.ijcai.org/proceedings/2017/177
- Kovařík et al., FOGs/FOSGs: https://arxiv.org/abs/1906.11110

---

### Ludii (Ludemic General Game System)

- **Origin**: Maastricht University, 2019-present. Cameron Browne et al.
- **Language**: Domain-specific ludeme language (S-expression-like)
- **Game coverage**: 1400+ games implemented. Primarily abstract strategy, but expanding to card games and dice games.
- **Universality**: Proven universal (2022 paper).

**What they got right:**
- Composable movement primitives (ludemes) — `(move Slide Orthogonal)` is vastly more readable than GDL predicates for the same concept
- Rich component library (board shapes, piece types, dice, cards)
- Game concepts as metadata (branching factor, draw rate, decisiveness)
- Equipment ontology is well-thought-out
- Actually playable — has a GUI, real games work

**Why it's not enough:**
- Monolithic evaluator — the Ludii runtime is a single-process Java app
- No client/server concept at all
- No visibility model for imperfect information (recent additions, still limited)
- Bespoke runtime — can't ship ludeme trees to arbitrary clients
- Language is complex (~2000 keywords) and hard to learn
- No WASM compilation target
- Academic focus: optimized for AI research, not production game platforms

**References:**
- https://ludii.games/
- https://arxiv.org/abs/2205.00451 (universality proof)

---

### Ludax (GPU-Accelerated DSL for Board Games)

- **Origin**: 2025. Graham Todd. Builds on Ludii concepts.
- **Language**: Ludii-inspired, compiles to JAX (GPU-accelerated Python)
- **Game coverage**: Narrow — 2-player, perfect-information, placement games only (Connect Four, Hex, Pente, etc.)

**What they got right:**
- Proves declarative game descriptions CAN compile to efficient execution
- Shows the path from "description" to "runnable validator"
- Clean separation of game definition from execution engine
- Web interface for interactive play (proof of concept)

**Why it's not enough:**
- GPU/RL-specific — designed for training AI agents at scale
- Extremely narrow game class (placement games only)
- No networking, no client/server, no visibility model
- JAX dependency — not portable to browsers or general clients
- No card games, no hidden information, no dice

**References:**
- https://arxiv.org/abs/2506.22609
- https://github.com/gdrtodd/ludax

---

### TAG (Tabletop Games Framework)

- **Origin**: Queen Mary University of London, 2020. GAIG Research group.
- **Language**: Java framework (imperative, not declarative)
- **Game coverage**: ~20 games implemented (Catan, Pandemic, Uno, Dominion, etc.)

**What they got right:**
- Best component taxonomy in the literature:
  - Containers: grid board, graph board, area, deck, hand, discard
  - Components: token, card, die, counter, tile
  - Properties: owner, visibility, position, value
- Turn order as a first-class concept (round-robin, alternating, reactive)
- Game analytics (branching factor, hidden info ratio, game length)
- JSON import for configuration data (card definitions, board layouts)
- Covers modern hobby games (deck-builders, area control), not just abstracts

**Why it's not enough:**
- Rules are imperative Java code (`ForwardModel` class per game)
- Not declarative — adding a game means writing Java
- No client/server split — single-process simulation
- No real-time, no networking
- "JSON import" is just data files (card text, board images), not rules

**References:**
- https://tabletopgames.ai/
- https://github.com/GAIGResearch/TabletopGames
- https://arxiv.org/pdf/2009.12065

---

### Partake

- **Origin**: Academic, recent. Formal language for board games.
- **Language**: Two intertwined languages — declarative relational + procedural episodes.

**What they got right:**
- Compositional: build complex games from simpler building blocks
- Zones with typed slots and capacity constraints
- Transitions as "move component from zone A to zone B if predicate"
- Clean separation of state (relational) from procedure (episode)
- Conciseness: game descriptions approach natural language length

**Why it's not enough:**
- Pure formalism — no implementation, no runtime
- No client/server concept
- No WASM, no compilation target
- Limited game coverage in examples
- Academic paper, not a usable system

**References:**
- https://cutfree.net/games/

---

### Regular Boardgames and Regular Games (Automata-Based)

This entry previously conflated two systems, dated them to 2024, and said
they had no implementation. All three were wrong.

- **Regular Boardgames (RBG)**: Kowalski, Mika, Sutowicz and Szykuła,
  *Regular Boardgames*, AAAI 2019 (vol. 33, pp. 1699–1706; arXiv
  1706.02462), University of Wrocław. Legal move sequences are described
  by a **regular language**.
- **It is implemented, and it is fast.** There is a published head-to-head,
  *An Empirical Evaluation of Two General Game Systems: Ludii and RBG*
  (arXiv:1907.00244). Dismissing it as theoretical was simply an error.
- **It is perfect-information only.** The paper is explicit: it is
  universal for finite *deterministic turn-based games with perfect
  information*, and says randomness and imperfect information "can be
  extended". So RBG has no visibility model — the opposite of what this
  document's matrix claimed.
- **Regular Games** is the separate follow-up from the same group, which is
  the one universal for finite turn-based games *with* imperfect
  information.

**What they got right:**
- Automata-based validation is computationally efficient (O(1) per transition)
- A real, benchmarked implementation, faster than Ludii on shared games
- Formal information set modeling (in the Regular Games follow-up only)

**Why it's not enough:**
- Automata get exponentially large for complex games
- No component ontology, no game design ergonomics
- No networking model, and no notion of who evaluates the automaton

**References:**
- Kowalski et al., Regular Boardgames, AAAI 2019: https://ojs.aaai.org/index.php/AAAI/article/view/3991
- arXiv: https://arxiv.org/abs/1706.02462
- Ludii vs RBG evaluation: https://arxiv.org/pdf/1907.00244
- Regular Games follow-up: https://arxiv.org/pdf/2511.10593

---

### Vassal Engine

- **Origin**: 2003-present. Open source. Large community.
- **Approach**: Shared virtual tabletop — pieces you can move, no rules.

**What they got right:**
- Battle-tested component model (counters, cards, dice, hex maps, boards)
- Proven at scale: thousands of game modules
- Shows that designers WANT a generic game platform
- Module format is well-understood (ZIP with XML + images)
- Network play works (peer-to-peer state sync)

**Why it's not enough:**
- Zero rules enforcement — humans must enforce rules themselves
- State sync is "last writer wins" — no conflict resolution
- No validation, no cheating prevention
- Legacy codebase (Java Swing era)
- Module format is presentation-focused, not rules-focused

**References:**
- https://vassalengine.org/

---

### Tabletop Simulator (Steam)

- **Origin**: 2015. Berserk Games. Commercial.
- **Approach**: Physics sandbox — literally simulate a table with objects.

**What they got right:**
- Proves massive demand for generic tabletop platform
- Lua scripting for automation (closest to "programmable rules")
- Workshop ecosystem (thousands of community game mods)
- Network multiplayer works

**Why it's not enough:**
- Physics engine is the wrong abstraction for turn-based games
- Lua scripts are imperative, per-game, not declarative or reusable
- No rules enforcement beyond what scripts manually implement
- Proprietary, closed platform
- Performance limited by physics simulation overhead

---

### BoardGameArena

- **Origin**: 2010. Commercial web platform. 500+ games.
- **Approach**: PHP/JS per-game implementation, centralized server.

**What they got right:**
- Proves the model works commercially
- Server-authoritative (no cheating)
- Turn management, ELO ratings, matchmaking all handled
- Real-time and asynchronous play

**Why it's not enough:**
- Every game is a bespoke PHP implementation — no reusable language
- Adding a game requires a full development project
- Closed ecosystem (must be accepted by BGA team)
- No declarative layer — it's just a web app framework for games
- No client-side validation — every action round-trips to server

---

---

## The Other Half: Who Is Trusted To Compute A Percept

Everything above is a *game description* system, and that literature is
crowded. The second half of this project — the trust column — belongs to a
different literature, and the gap between the two is the finding.

**Not one of the GDL family says who evaluates `sees`.** GDL-II's
semantics presume a game master that computes each player's percepts
honestly and tells no one else. That assumption is never stated as an
assumption, because in a competition setting it is free: the referee is
the organiser's program. Every language in the table above inherits it.
There is no column for it in any of them, and there is no construct in any
of them that could carry one. Our `authority.server_only` /
`client_verifiable` and `trust_mode` are the part with no counterpart in
that literature.

### Practitioner comparison: boardgame.io

Not declarative and not in the table above, but it is what a practitioner
will actually compare us to. A game defines a `playerView({ G, ctx,
playerID })` that returns a filtered copy of the state for that player —
precisely our redaction function, written by hand per game rather than
derived from a declaration. Worth citing for exactly that reason: it shows
the function is the right shape, and that everyone writing one writes it
bespoke. (Its multiplayer client no longer runs `playerView` locally,
which is the same conclusion we reached about where redaction has to
happen.)

- https://github.com/boardgameio/boardgame.io

### OpenSpiel (DeepMind)

Games are code, not declarations, so it is not a competitor to the schema.
It matters because it carries a careful formal model of imperfect
information behind the implementations, and because its game list is the
de facto benchmark set.

### Secure-computation compilers — the real neighbours

These are the systems that do, for general programs, what this project did
by hand for 380 zone declarations.

- **Fairplay** (Malkhi, Nisan, Pinkas, Sella, USENIX Security 2004) and its
  SFDL — the ancestor: write a function, get a two-party secure protocol.
- **Wysteria** (Rastogi, Hammer, Hicks, IEEE S&P 2014) — a functional
  language for *mixed-mode* secure computation, interleaving local private
  work with joint secure computation, with a refinement type system whose
  soundness theorem says one party's data reaches another only through an
  agreed secure computation. That theorem is the formal version of what
  `trust_mode` asserts informally.
- **Viaduct** (Acay, Recto, Gancher, Myers, Shi, PLDI 2021) — **the one to
  read.** You annotate a program with an information-flow policy and *the
  compiler selects the protocol*: MPC, zero-knowledge proofs, commitments,
  replication. Structurally this is the thing we did by hand when we
  mapped zone declarations onto ZT profiles. The honest framing of our
  contribution is: Viaduct does protocol selection generically for
  programs; we did it manually for one domain, and the domain turned out to
  have few enough shapes that the mapping is a finite table. That is a
  weaker claim than Viaduct's and a more specific one.
  - https://www.cs.cornell.edu/andru/papers/viaduct — code at
    https://github.com/apl-cornell/viaduct

### Games as cryptography — existence proofs, not languages

- **Mental poker**: Shamir, Rivest and Adleman (1979) through Barnett and
  Smart (2003). Specifies a protocol for *one* game. Our shuffle-and-deal
  profile is Barnett–Smart; we did not invent it, we gave it a transport
  and a declaration that selects it.
- **Dark Forest** (2020): a real hidden-information game whose hidden state
  is enforced by zkSNARKs. Hand-rolled, one game, no description language.

### What is actually new here

Stated as narrowly as it can be defended: we are not aware of prior work
that takes a large catalogue of real games' **declared** hidden state and
asks, shape by shape, which cryptographic primitive each shape requires —
and finds that the shapes are few, that they are related, and that three
of them had no construction written down. The
deal-to-a-set / hidden-audience / standing-state taxonomy in
[BINDING-MLS.md](BINDING-MLS.md) does not correspond to anything in either
literature above.

Two caveats kept deliberately:

1. The claim is about the *survey method and its result*, not about the
   cryptography. Every primitive used is someone else's.
2. The place a counterexample is most likely to exist and be unknown to us
   is the autonomous-worlds / zk-gaming space, where much of this is being
   rebuilt informally and published outside the venues above. Before
   making any novelty claim in writing, search there.

---

## Summary Matrix

| System | Declarative | Client/Server | Vis. Model | Components | Movement | Practical | WASM |
|--------|:-----------:|:-------------:|:----------:|:----------:|:--------:|:---------:|:----:|
| GDL | Yes | No | Yes (GDL-II) | No | No | No | No |
| boardgame.io | No | Client/Server | Yes (by hand) | Partial | No | Yes | n/a |
| Ludii | Yes | No | Partial | Yes | Yes | Somewhat | No |
| Ludax | Yes | No | No | Minimal | Minimal | No | No |
| TAG | No | No | No | Yes | No | Research | No |
| Partake | Yes | No | No | Partial | Partial | No | No |
| Regular Boardgames | Yes | No | **No** | No | No | Yes | No |
| Regular Games | Yes | No | Yes | No | No | Research | No |
| Vassal | No | P2P | No | Yes | No | Yes | No |
| TTS | No | Client/Server | No | Physics | No | Yes | No |
| BGA | No | Server-auth | Implicit | Bespoke | Bespoke | Yes | No |
| Screentop.gg | No | Client/Server | No | Yes | No | Yes | No |
| The Game Crafter | No | No | No | Yes (2967) | No | Mfg only | No |
| Tabletopia | No | Client/Server | No | Yes | No | Yes | No |
| **Baize** | **Yes** | **Yes** | **Yes** | **Yes** | **Yes** | **Yes** | **Yes** |

## What We Steal

| Source | Concept | Adaptation |
|--------|---------|-----------|
| GDL | Relational state model | Use it, but with readable syntax (YAML/JSON, not Datalog) |
| GDL-II | `sees(player, percept)` visibility tiers | Public/Private/Hidden zone classification |
| Ludii | Movement primitive library | Steal vocabulary: slide, hop, step, leap, place, draw |
| Ludii | Ludeme composability | Direction + condition + effect composition |
| TAG | Component ontology | Token, card, die, counter, tile, board types |
| TAG | Turn order taxonomy | Alternating, round-robin, simultaneous, reactive |
| Partake | Zone model with capacity | Typed zones with constraints |
| Partake | Compositional game definition | Build complex from simple |
| Regular Boardgames | Efficient automata validation | Compile movement rules to fast validators |
| FOGs/FOSGs | Public/private observation factoring | Convergent support for our visibility tiers |
| boardgame.io | `playerView(G, ctx, playerID)` | Same function, derived from declarations rather than hand-written |
| Viaduct | Policy annotation → protocol selection | Same move, done by hand for one domain |
| Barnett–Smart | Mental poker shuffle and deal | ZT profile 3 is this protocol |
| Vassal | Proven component vocabulary | Hex grids, counters, card decks, maps |
| BGA | Server-authoritative model | But declarative, not bespoke PHP |
| BGA | Static material / dynamic state separation | Schema (cached) vs state (live) |
| BGA | Deck, Stock, Zone framework primitives | Our zone types map 1:1 |
| Ludax | Declarative → compiled execution | But target WASM, not GPU |
| Screentop.gg | Asset→Component→Variant→Object hierarchy | Template→Type→Instance→Placement |
| The Game Crafter | Physical form-factor catalog (2,967 pieces) | Optional `physical` metadata per component |
| Tabletopia | Real-world dimensions, 3D mesh support | Physical size for AR/manufacturing export |
