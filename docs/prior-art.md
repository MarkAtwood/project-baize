# Baize — Prior Art Survey

An assessment of existing systems: what each got right, and why none of
them solves the problem Baize addresses.

**Verified 2026-12-13** against primary sources. Every entry below was
checked; nine claims were wrong, including two that this project's
positioning rested on, and those are marked in place rather than quietly
deleted. Vendor figures (game counts, module counts, part counts) drift
monthly, so every number here holds as of the verification date and is
worth re-checking before it is relied on.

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
  the other way round. **Cite the 2008 revision**: there are two documents
  under the number LG-2006-01, and the canonical one Stanford still serves
  is March 2008 by **Love, Hinrichs, Haley, Schkufza and Genesereth** —
  five authors. The three-author April 2006 text is superseded. (Sam
  Schreiber maintains `ggp-base` and is an author of neither.)
- **Language**: Datalog (Prolog-like logic programming)
- **The later versions are Thielscher's, not Genesereth's.** GDL-II
  (Thielscher, *A General Game Description Language for Incomplete
  Information Games*, AAAI 2010) adds exactly two keywords: `sees` and
  `random`. GDL-III adds one more for introspection — proposed by
  Thielscher at ECAI 2016, with the epistemic treatment in
  *GDL-III: A Description Language for Epistemic General Game Playing*,
  IJCAI 2017.
- **Universality**: the proof is a **GDL-II** result, not a GDL-I one —
  Thielscher, *The General Game Playing Description Language Is Universal*,
  IJCAI 2011, pp. 1107-1112, which relates GDL-II to finite extensive-form
  games in both directions. Theorem 3's construction relies on `random` and
  `sees`, so it does not specialise to GDL-I; for plain GDL-I the
  literature offers an assertion, not a theorem. Universal in
  **expressiveness, not compactness** — the construction is of the order of
  the game tree. GDL-III is *not* shown universal: IJCAI 2017 proves
  termination becomes **undecidable** there.
- **Game coverage**: Any finite game can be expressed. Practically, counted
  live from the canonical repository service: **314** games in `base`,
  **276** in `dresden`, **75** in `stanford` (games.ggp.org). An earlier
  version of this file said "~150", which matches no repository.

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

**`sees` versus Baize's visibility tiers, stated against Baize.** `sees(?r, ?p)` is arbitrary Datalog over the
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
of Partially Observable Multiagent Decision Making* (Artificial
Intelligence 303, 2022), whose factored-observation games — FOGs in v1, factored-observation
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
- Kovařík, Schmid, Burch, Bowling and Lisý, *Rethinking Formal Models of
  Partially Observable Multiagent Decision Making* — cite the journal
  version, **Artificial Intelligence 303 (2022), article 103645**, DOI
  10.1016/j.artint.2021.103645, not the 2019 preprint:
  https://arxiv.org/abs/1906.11110
- Thielscher, GDL-III proposal, ECAI 2016, pp. 1630-1631:
  *GDL-III: A Proposal to Extend the Game Description Language to General
  Epistemic Games*

---

### Ludii (Ludemic General Game System)

- **Origin**: Maastricht University, Cameron Browne. The Digital Ludeme
  Project ran **2018-04-01 to 2023-12-31** (ERC Consolidator Grant 771292,
  acronym LUDEME) — not "2019-present". Ludii the software is still
  shipping (1.3.14, Feb 2025); the *project* is closed.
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
- ~~No visibility model for imperfect information~~ — **this was wrong, and
  it was the worst error in this document.** See below.
- Bespoke runtime — can't ship ludeme trees to arbitrary clients
- Language is complex (~550 ludemes, ~250 grammar productions — an earlier
  version of this file said "~2000 keywords", which was about 4x too high)
  and hard to learn
- No WASM compilation target
- Academic focus: optimized for AI research, not production game platforms

**Ludii's visibility model, stated correctly.** Ludii has a first-class,
per-player, **per-site** visibility model in the language today, and it is
*finer-grained than ours*. The `hiddenData` enum has seven independently
hideable attributes — `Invisible`, `What`, `Who`, `State`, `Count`,
`Rotation`, `Value` — so a description can hide *which* piece occupies a
site, *whose* it is, the stack count, the local state, the rotation or the
value, each separately. The ludemes are `(set Hidden <hiddenData> at:<int>
[level:<int>] to:<player>|to:<roleType>)`, with matching `(is Hidden ...)`
and `(sites Hidden ...)`, composable with `forEach Player`, `forEach Team`
and `(players Ally of:(next))`. The game state carries a per-location
`hidden` vector.

**Ludii can express hidden information**, and more of it, more precisely,
than this schema can. Our zone-level
`public` / `hidden` / `{private: role}` is coarser than Ludii's
per-site-per-attribute model on every axis except one: ours says who may
*compute* the answer. Ludii's `(set Hidden ... to: player)` is a directive
to an evaluator about display and state; it is not a confidentiality
guarantee against that evaluator, because there is no adversary in the
model. That is the only distinction that survives, and it is the only one this
comparison rests on.

The one criticism that may hold is about Ludii's shipped **AI agents**
rather than its language — a non-primary source claims they effectively
ignore hidden state and play clairvoyantly. That is unverified against a
primary source and is a claim about agent implementations, so do not use it
without checking.

**References:**
- https://ludii.games/
- Soemers, Piette, Stephenson and **Browne** (Browne is *last* author, not
  lead), *The Ludii Game Description Language is Universal*, **IEEE
  Conference on Games 2024** (arXiv:2205.00451, 2022 preprint). It proves
  L-GDL universal for finite **non-deterministic and imperfect-information**
  extensive-form games — so the universality proof itself already covers
  hidden information: https://arxiv.org/abs/2205.00451
- Game count: **1,621 entries** in the Ludii Portal library as of Ludii
  1.3.14. An older paper figure was "over 750 fully playable games", the
  library including historical reconstructions and variants:
  https://ludii.games/library.php
- Stated aim, verbatim: "the thousand most **important** traditional
  strategy games throughout history" (not "most influential")

---

### Ludax (GPU-Accelerated DSL for Board Games)

- **Origin**: Todd, Padula, Soemers, Earle and Togelius — Todd is first
  author, not sole author. Preprint 2025 (arXiv:2506.22609); published as
  *Ludax: A GPU-Accelerated Description Language for Board Games*,
  **Reinforcement Learning Journal vol. 7 (2026)**, presented at RLC.
  Builds on Ludii's description language and PGX.
- **Language**: Ludii-inspired, compiles to JAX (GPU-accelerated Python)
- **Game coverage**: Narrow — 2-player, perfect-information, turn-based
  board games with **place, step, hop and slide** moves. "Placement games
  only" was wrong: the benchmarks include English Draughts, Dai Hasami
  Shogi and Wolf and Sheep, which are movement games. Its stated limits are
  no irregular boards and no distinct gameplay phases.

**What they got right:**
- Proves declarative game descriptions CAN compile to efficient execution
- Shows the path from "description" to "runnable validator"
- Clean separation of game definition from execution engine
- Web interface for interactive play (proof of concept)

**Why it's not enough:**
- GPU/RL-specific — designed for training AI agents at scale
- Narrow game class, and no phases or irregular boards
- No networking, no client/server, no visibility model
- JAX dependency — not portable to browsers or general clients
- No card games, no hidden information, no dice

**References:**
- https://arxiv.org/abs/2506.22609
- https://github.com/gdrtodd/ludax

---

### TAG (Tabletop Games Framework)

- **Origin**: Gaina, Balla, Dockhorn, Montoliu and Perez-Liebana, 2020.
  GAIG at Queen Mary University of London for four of the five; Montoliu is
  at Universitat Jaume I. **arXiv:2009.12065 is not a conference paper** —
  it is self-described "living documentation" with no venue. For a citable
  venue use the short paper *TAG: A Tabletop Games Framework*, same
  authors, **EXAG workshop at AIIDE 2020**.
- **Language**: Java framework (imperative, not declarative)
- **Game coverage**: **seven** at publication; roughly **65** in the
  current tree (68 `GameType` constants, four of them Dominion variants).
  "~20" matched neither. Catan, Pandemic, Uno and Dominion are all really
  there.

**What they got right:**
- Best component taxonomy in the literature. The **real** one, from
  `ComponentType`, is: `DECK`, `AREA`, `BOARD`, `BOARD_NODE`, `CARD`,
  `COUNTER`, `DICE`, `TOKEN`. An earlier version of this file listed
  "tile", "hand" and "discard" as types and claimed properties "owner,
  visibility, position, value" — **that list was invented.** `Component`
  has exactly `componentID`, `type`, `properties`, `ownerId`,
  `componentName`: no visibility and no position.
- Per-player visibility of **container contents** as a first-class concept:
  `VisibilityMode { VISIBLE_TO_ALL, HIDDEN_TO_ALL, VISIBLE_TO_OWNER,
  TOP_VISIBLE_TO_ALL, BOTTOM_VISIBLE_TO_ALL, MIXED_VISIBILITY }`, with
  per-player per-card booleans in `PartialObservableDeck`. This is the
  closest prior art to our zone visibility, and it is a container property,
  not a component property.
- Turn order as a first-class concept (round-robin, alternating, reactive)
- Game analytics (branching factor, hidden info ratio, game length)
- JSON import for configuration data (card definitions, board layouts)
- Covers modern hobby games (deck-builders, area control), not just abstracts

**Why it's not enough:**
- Rules are imperative Java code (`ForwardModel` class per game)
- Not declarative — adding a game means writing Java
- No client/server split — single-process simulation

**There is nothing to import.** TAG was proposed
several times as an importer source, on the theory that its ~65 games would
grow our corpus without anyone's permission. That theory was wrong and the
two lines above are why: every game is a cluster of Java classes
(`<Name>ForwardModel`, `<Name>GameState`, `<Name>Parameters`,
`gui.<Name>GUIManager`), named in the 68-constant `GameType` enum, and the
rules live in the forward model as imperative code. There is no declarative
game description anywhere in TAG, so an importer cannot produce a Baize
definition from one — not lossily, but at all.

Of 64 directories under `data/`, **three** carry deck data: `catan`,
`dicemonastery` and `pandemic`. The rest are images, rulebook PDFs and
`ruleSummary.txt` files; `data/loveletter`, for instance, is ten PNGs, a
background JPEG, an attributions file, a rule summary and a rulebook PDF,
and not one line about how Love Letter is played. The other JSON in the tree is parameter tuning (`NoTrading.json`,
`SizeDistortion.json`, `Improvements.json`), not rules. TAG is closer to
boardgame.io than to GDL or Ludii: a framework you write games *in*, not a
language you write games *as*.

**A visibility mode in their data that their enum does not define.** The deck
files declare a `visibility` per deck, loaded at `Deck.java:114` by
`VisibilityMode.valueOf((String) deck.get("visibility"))`. The values used
are `VISIBLE_TO_ALL`, `HIDDEN_TO_ALL` and — in
`data/dicemonastery/decks.json` — `FIRST_VISIBLE_TO_ALL`, which is **not a
member of `CoreConstants.VisibilityMode`**. A repository-wide search finds
that string in exactly one place, that data file, and nowhere in the Java,
so `valueOf` would throw on it: either those decks never reach the generic
loader or the data is unreachable. Recorded because it is the kind of thing
a reviewer checks, and because it is evidence for a point we make elsewhere:
a model nothing enforces drifts from the data that claims to use it.

The nearest Baize has to `TOP_VISIBLE_TO_ALL` and `FIRST_VISIBLE_TO_ALL` is
Skip-Bo's synthetic `stockpile_top` zone, which costs no vocabulary. We
considered adopting the distinction and declined; see the counter-leak note,
where adopting Ludii's `Count` distinction *did* earn its place.

#### Corpus coverage against TAG

TAG's `GameType` enum is an independently assembled roster, which makes it
useful for the question an importer was supposed to answer: whether Baize's
catalogue was chosen to flatter the model. Measuring beats importing, needs no
one's permission, and is the methodology statement a paper can carry.

**28 of TAG's 68 constants (41%) correspond to a Baize definition, covering
24 distinct games.** Four of the 68 are Dominion variants and one is a poker
variant, so the distinct-game figures on both sides are a little kinder than
the raw percentage.

Matched: Pandemic, Tic-Tac-Toe, Connect 4, Love Letter, Uno, Dots and Boxes,
Poker and Leduc Poker (both to `texas-holdem`), Risk, Diplomacy, Dominion and
its three variants, Sushi Go, Catan (`settlers-of-catan`), Stratego, Hanabi,
Power Grid, Resistance (`the-resistance`), Hearts, Cribbage, Chinese
Checkers, Backgammon, Mastermind, Chess, Rummy (`gin-rummy`), and Perudo
(`liars-dice`: Perudo, Dudo and Liar's Dice are one family).

The 40 unmatched games fall into five clusters, with no remainder:

| cluster | n | games |
|---|---|---|
| Trick-taking | 13 | Spades, Whist, Euchre, Klaverjassen, Pitch, Sueca, Scarto, Scopa, President, Skitgubbe, Agram, Cuckoo, Schwimmen |
| Larger designer games, mixed genre | 12 | Terraforming Mars, Puerto Rico, Root, Descent 2e, Battlelore, 7 Wonders, Colt Express, Monopoly, Monopoly Deal, Lawn and Order, Ventlife, War of the Toads |
| Shedding / set-collection | 6 | Exploding Kittens, Go Fish, Sea Salt and Paper, Crazy Eights, Virus, Saboteur |
| Push-your-luck / dice | 5 | Blackjack, Diamant, Can't Stop, Pickomino, Golf Six |
| Abstract / historical | 4 | Goofspiel, Hare and Tortoise, XII Scripta, Pente Grammai |

The clusters are not equally interesting. **Trick-taking is the same mechanic
thirteen times** in different languages, and TAG itself factors it into a
shared `tricktaking` package; implementing one makes the rest cheap, and the
thirteenth teaches nothing the first did not.

The second row was first written here as "modern euro / heavy", with the
claim that it was the real gap because it held the games with the richest
private state and Baize had none of them. **That was wrong twice over and is
corrected rather than quietly reworded.** It is not a genre: it bundles two
miniatures and dungeon-crawl games (Battlelore, Descent 2e) with an
asymmetric wargame (Root), a 1935 roll-and-move (Monopoly) and its card
spin-off, alongside three actual eurogames (Puerto Rico, 7 Wonders,
Terraforming Mars). And Baize does not lack eurogames: it has Settlers of
Catan, which *defined* the category, and Ticket to Ride, each with a
genuinely private hand — `development_cards` and `destination_tickets` are
both `{private: owner}`. What the row shares is only being larger than a deck
of cards: more component types and more subsystems.

The three capabilities that claim named fare differently when checked, and
only one of them is actually thin:

| capability | in the corpus? |
|---|---|
| Hidden tableaux / private hands | Yes, widely — including both eurogames above |
| Simultaneous selection | Yes, fifteen games declare a simultaneous phase; Sushi Go is 7 Wonders' drafting mechanic |
| Variable asymmetric player powers | **Barely — Coup alone** |

So the honest gap is **variable asymmetric player powers**, not euros and not
hidden information. Every TAG game in that row which has them — Root's
factions, Puerto Rico's roles, Terraforming Mars' corporations, Descent's
overlord — would exercise something the corpus has one instance of. A
reviewer should be pointed at that one line, and the earlier claim should not
be repeated.

The gaps are tracked as work rather than left in prose: see the TAG-coverage
epic in the issue tracker.
- No real-time, no networking
- "JSON import" is just data files (card text, board images), not rules

**References:**
- https://tabletopgames.ai/
- https://github.com/GAIGResearch/TabletopGames
- https://arxiv.org/pdf/2009.12065

---

### Partake — NOT CITABLE, kept only as a lead

**Not citable.** https://cutfree.net/games/ is an unsigned, undated,
unfinished draft: no author, no affiliation, no venue, no
DOI. Its abstract begins "TODO: update" and the body carries notes to self.
By site ownership the author is probably Scott Kovach, but that is inference,
not attribution — and the site's own project list does not mention Partake,
listing instead a successor called *Turn*. Treat Partake as an abandoned or
renamed precursor and follow *Turn* if this line matters.

- **Language**: Two intertwined languages — declarative relational +
  procedural episodes. (This much the draft does say.)

**What they got right:**
- Compositional: build complex games from simpler building blocks
- Zones with typed slots and capacity constraints
- Transitions as "move component from zone A to zone B if predicate"
- Clean separation of state (relational) from procedure (episode)
- Conciseness: game descriptions approach natural language length

**Why it's not enough:**
- Not a citable system. The "no implementation" claim an earlier version of
  this file made is also unsupported — the draft itself refers to "the
  implementation of Partake"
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
- **It is implemented.** Dismissing it as theoretical was an error.
- **It is not faster than Ludii.** An earlier version of this file claimed
  it was, citing *An Empirical Evaluation of Two General Game Systems:
  Ludii and RBG* (Piette, Stephenson, Soemers, Browne, arXiv:1907.00244,
  IEEE CoG 2019) for it. That paper says the **opposite** — "Ludii
  outperforms RBG in terms of playouts per second in all evaluated games,
  except for Breakthrough ... and English Checkers" — and all four of its
  authors are the Ludii team, so it is not a neutral head-to-head. The RBG
  group's own later paper reports native RBG far ahead of Ludii (Chess 995
  vs 113 playouts/s, Connect Four 914,514 vs 55,858).
  **The honest statement is: each group's self-published benchmark favours
  its own system, and there is no neutral comparison.** Say that, or say
  nothing about speed.
- **It is perfect-information only.** The paper is explicit: it is
  universal for finite *deterministic turn-based games with perfect
  information*, and says randomness and imperfect information "can be
  extended". So RBG has no visibility model — the opposite of what this
  document's matrix claimed.
- **Regular Games** is the follow-up: Miernik, Szykuła, Kowalski, Cieśluk,
  Galas and Pawlik, *Regular Games — an Automata-Based General Game Playing
  Language*, **AAAI 2026**, pp. 29600-29607 (arXiv:2511.10593). "Same
  group" is fair — Szykuła and Kowalski carry over — but **Miernik is first
  author, not Kowalski**. Theorem 1 makes it universal for all finite
  turn-based games, covering imperfect information **and randomness with
  rational probabilities**, not just imperfect information.

**What they got right:**
- Automata-based validation is computationally efficient (O(1) per transition)
- A real implementation with published benchmarks (see the caveat above)
- Formal information set modeling (in the Regular Games follow-up only)

**Why it's not enough:**
- Automata get exponentially large for complex games
- No component ontology, no game design ergonomics
- No networking model, and no notion of who evaluates the automaton

**References:**
- Kowalski et al., Regular Boardgames, AAAI 2019: https://ojs.aaai.org/index.php/AAAI/article/view/3991
- arXiv: https://arxiv.org/abs/1706.02462
- Ludii vs RBG evaluation: https://arxiv.org/pdf/1907.00244
- Regular Games, AAAI 2026: DOI 10.1609/aaai.v40i35.40203, preprint
  https://arxiv.org/abs/2511.10593

---

### Vassal Engine

- **Origin**: began as Virtual Advanced Squad Leader (VASL) in **1996**,
  Rodney Kinney; the generic Vassal engine was established by the end of
  **2002**. "2003" was wrong. GNU LGPL v2.1 or later.
- **Approach**: Shared virtual tabletop — pieces you can move, no rules.

**What they got right:**
- Battle-tested component model (counters, cards, dice, hex maps, boards)
- Proven at scale: **3,200+ modules** (vendor figure; the library was
  restructured in 2025, so older counts in circulation are stale)
- Shows that designers WANT a generic game platform
- Module format is well-understood (ZIP with XML + images)
- Network play works, but **not peer-to-peer by default**: "Most Vassal
  games are played in real time on the Vassal Server", which the project
  runs. Direct P2P is an opt-in alternative requiring a preference change
  and exchanged addresses. The server only relays — it arbitrates nothing.

**Why it's not enough:**
- Zero rules enforcement — humans must enforce rules themselves
- No conflict resolution — but **not** by "last writer wins", which no
  Vassal document describes. The real mechanism is per-action command
  broadcast plus an explicit *manual* whole-state resync against a chosen
  peer: "any side selection, piece movement and map selections you have
  performed will be reset and replaced with the game information of the
  player you synchronized to." No merge and no validation, so the
  conclusion stands and the mechanism was mis-stated.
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
- Workshop ecosystem — **tens of thousands** of mods (37,389 Board Games
  and 28,350 Card Games items, categories overlapping)
- Network multiplayer works

**Why it's not enough:**
- Physics engine is the wrong abstraction for turn-based games
- Lua scripts are imperative, per-game, not declarative or reusable
- No rules enforcement beyond what scripts manually implement
- Proprietary, closed platform
- Performance limited by physics simulation overhead

---

### BoardGameArena

- **Origin**: 2010, Grégory Isabelli and Emmanuel Colin. **Acquired by
  Asmodee on 11 February 2021** — this document never named an owner.
  **1,474 games** today (1,188 public + 286 beta); "500+" was years stale,
  and 227 were added in 2025 alone.
- **Approach**: PHP/JS per-game implementation, centralized server.

**What they got right:**
- Proves the model works commercially
- Server-authoritative (no cheating)
- Turn management, ELO ratings, matchmaking all handled
- Real-time and asynchronous play

**Why it's not enough:**
- Every game is a bespoke implementation — PHP server logic plus a
  per-game JS/TS client — with no reusable language
- Adding a game requires a full development project
- Closed ecosystem (must be accepted by BGA team)
- No declarative layer — it's just a web app framework for games
- ~~No client-side validation — every action round-trips to server~~
  **This was wrong, and it is the second-worst error in this document.**
  BGA Studio has client-side `this.checkAction()` alongside the server's
  `self::checkAction()`, and **client states** —
  `this.setClientState("client_playerPicksLocation", ...)` — which resolve
  multi-step interactions locally with no round-trip and no state change
  visible to other players. BGA's own dev blog calls `setClientState`
  "often the simplest, and best, choice", at the cost of duplicating
  validation client-side.

  The accurate criticism is narrower: BGA is **server-authoritative**, and
  its client-side validation is *duplicated by hand per game* rather than
  derived from a shared declaration. That duplication is the thing this
  schema removes. BGA does have client-side validation; what it does not
  have is one declaration to derive it from.

---

---

## The Other Half: Who Is Trusted To Compute A Percept

Everything above is a *game description* system, and that literature is
crowded. The second half of this project — the trust column — belongs to a
different literature, and the gap between the two is the finding.

**An earlier version of this document said "not one of the GDL family says
who evaluates `sees`". That is false, and it was the most load-bearing
error here.** Both papers say exactly who does. GDL-II (AAAI 2010) spells
out a **Game Controller**: "Send to each r ∈ R \ {random} the set of
percepts ... In this setup the control program knows all moves and hence
can always compute all percepts." Schiffel and Thielscher (JAIR 49, 2014)
name a **Game Master**: "It is straightforwardly implemented on a Game
Master, which runs a game by collecting all moves, which allows it to
maintain the actual game state and thus to compute all percepts."

The claim survives only in its narrow form, which is still the whole gap:
**no GDL variant models the Game Master as untrusted.** Neither paper
considers a dishonest, compromised or adversarial Game Master; neither
flags trust as an assumption; there is no adversary anywhere in the
semantics. The authority is explicit and named — it is simply assumed
honest, because in a competition it is the organiser's own program. Every
language in the table above inherits that assumption. There is no column
for it in any of them, and no construct that could carry one.

The accurate charge is that the authority is never *modelled as
untrusted*, not that these languages never say who computes what -- they
do. Baize's `authority.server_only` and `client_verifiable` are the part
with no counterpart in that literature.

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
Lanctot et al. (27 authors), *OpenSpiel: A Framework for Reinforcement
Learning in Games*, arXiv:1908.09453, **2019**. It matters because its game
list is the de facto benchmark set and because it sets out terminology and
concepts for imperfect-information games. Do not call this "a careful
formal model" — the paper offers "terminology, core concepts, and
algorithms", and the stronger phrasing is not supported by it.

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
  the authority declaration asserts informally.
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
[docs/bindings/mls.md](docs/bindings/mls.md) does not correspond to anything in either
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
| Ludii | Yes | No | **Yes (finer than ours)** | Yes | Yes | Yes | No |
| Ludax | Yes | No | No | Minimal | Minimal | No | No |
| TAG | No | No | Containers only | Yes | No | Research | No |
| Partake (not citable) | Yes | No | No | Partial | Partial | No | No |
| Regular Boardgames | Yes | No | **No** | No | No | Yes | No |
| Regular Games | Yes | No | Yes | No | No | Research | No |
| Vassal | No | Central server (P2P optional) | No | Yes | No | Yes | No |
| TTS | No | Client/Server | No | Physics | No | Yes | No |
| BGA | No | Server-auth (+ client states) | Implicit | Bespoke | Bespoke | Yes | No |
| Screentop.gg | No | undocumented | undocumented | Yes | No | Yes | No |
| The Game Crafter | No | No | No | Yes (~2,900) | No | Mfg only | No |
| Tabletopia | No | undocumented | No | Yes | No | Yes | No |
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
| Screentop.gg | Component→Variant→Object hierarchy (their terms; "Asset" is an image a Variant references, not the parent — the four-level chain was our gloss) | Template→Type→Instance→Placement |
| The Game Crafter | Physical form-factor catalog (~2,900 parts as of 2026-12; the figure drifts monthly and "2,967" matched no snapshot. The "92 meeple shapes" claim is unverifiable — drop it) | Optional `physical` metadata per component |
| Tabletopia | Real-world dimensions ("1 world unit = 1 cm") and .OBJ mesh upload, the latter gated to Designer Pro | Physical size for AR/manufacturing export |
