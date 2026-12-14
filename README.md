# Baize

A declarative language for turn-based card and board games. It separates
game topology, components and constraints from the authoritative server, so
that most of the work happens on the client and the server is reduced to a
sequencer and a hidden-state oracle.

**Baize** is the green felt cloth that covers card tables, billiard tables
and gaming surfaces: the surface everything plays out on, present in every
game, belonging to none of them.

## Play it

```bash
docker build -t baize .
docker run --rm -p 8080:8080 baize
# then open http://localhost:8080
```

One container holds the server, the engine, the web client and every game
definition, and one binary serves the API and the pages on one port. There
is nothing to configure and no second process. Pick a game in the lobby,
press **Open a table**, and send the join link to whoever is taking the
other seat.

Two environment variables change anything that needs changing:
`BAIZE_BIND_ADDR` (default `[::]:8080`) and `BAIZE_DATA_DIR` (default
`/app/data`, a volume).

`scripts/smoke-test.sh` builds the image, starts it, and plays a game of
tic-tac-toe through the published port to a win, checking that both seats
agree on the history hash and that the randomness seed is revealed when the
game ends. It uses docker, or podman if that is what you have.

## The three tiers

**Tier 1 — declarative schema, CEL and perturbers** covers most games. JSON
definitions, validated against JSON Schema (draft 2020-12), describe zones,
components, movement primitives, visibility and win conditions.
[CEL](https://github.com/google/cel-spec) expressions evaluate end
conditions and movement constraints. Structured perturber effects handle
state mutation — captures, chain reactions, puzzle moves — with guaranteed
termination. A definition can declare a `library` of named CEL expressions
and perturber sequences.

**Tier 2 — WASM extensions** covers the rest: complex scoring
(tile-placement fields, Go territory), graph algorithms (connection games,
supply lines), and chain reactions that need a flood fill. The same WASM
binary runs on client and server. Deterministic, sandboxed, no I/O. Felt is
the language most extensions are written in — pure, total, board-native,
compiling to WASM GC.

**Tier 3 — trust services** is the irreducible minimum: hidden state,
randomness, move sequencing, conflict resolution. For perfect-information
games the server is only a notary.

For imperfect-information games the default is a trusted server, but the
authority declaration is a transport-independent interface: it describes
*what trust is needed*, not *who provides it*. Each `server_only` operation
declares which of seven classes of trust it needs — hidden state, a query
over hidden state, public randomness, a secret aggregate, a race, a standing
value, a secret audience — and each class has a known cryptographic
replacement: commit-reveal for dice rolls, mental poker for shuffling
(SRA 1979; Barnett & Smart 2003), commit-reveal for simultaneous moves.
Which replacement is the transport's choice, not the definition's, so the
schema does not change between a trusted server and a peer-to-peer protocol. Commit-reveal for randomness
ships early deliberately, to hold the protocol space open in every client
implementation before full mental poker lands.

## Status

The core is complete and the catalog plays. Each game in `games/` has
gameplay tests; none are skipped and nothing is stubbed. Both engines —
Rust and Python — implement the same schema and are held to each other by
cross-implementation test vectors in `tests/vectors/`. The Felt compiler is
complete. Commit-reveal, simultaneous move collection, mental poker, fog of
war, action triggers with claim windows, and partnerships with team win
propagation are implemented in both engines.

| Component | What it does |
|-----------|--------------|
| `schema/` | Five JSON Schemas: game definitions, state, actions, events, component registry |
| `engine/` | Rust core: parse, validate, state machine, move generation, transitions, CEL end conditions, perturber effects, commit-reveal, mental poker, hash-chained events, visibility filtering, fog of war, sparse and dense grids, cell stacking, partnerships |
| `python/` | Reference implementation, feature-parallel with Rust, plus game analysis, a Jupyter notebook, a terminal CLI, an interactive REPL, an agent framework (random, greedy, MCTS), a notation adapter, and hypothesis fuzzing |
| `server/` | Axum WebSocket server: rooms, hidden-state vault (ChaCha20Rng), per-player visibility, rate limiting, token auth, spectator isolation, persistence, WASM sandbox host, claim window timeouts, graceful shutdown |
| `felt/` | Felt compiler: lexer, recursive-descent parser, type checker with polymorphic type variables, call graph checker, WASM GC codegen, builtins compiled to host imports, CLI |
| `client/` | TypeScript: types for every schema, Web Components (`<baize-game>`, `<baize-board>`, `<baize-hand>`, `<baize-clock>`, `<baize-score>`), WASM engine wrapper, reconnecting WebSocket, drag-and-drop |

Run `bd ready` for open work and `bd list` for live issue state.

### Tools

```bash
python -m baize.repl [game.json]             # interactive engine REPL
python -m baize.cli <server_url> <room_id>   # terminal game client
```

The REPL loads definitions locally: step through moves, inspect state, test
CEL expressions, run perturber effects, undo. No server required. The CLI
connects to a running server over WebSocket.

### Non-goals

Out-of-band player communication — chat, voice, emoji — is out of scope.
Baize handles game state, rules and trust. Player communication belongs in
external tools.

## Games

The reference catalog in `games/` runs from a nine-cell grid to a
four-faction asymmetric wargame. A sample:

| Game | Information | Notable features |
|------|------------|-----------------|
| Tic-Tac-Toe | Perfect | Simplest definition; library CEL expressions; zero server authority |
| Chess | Perfect | All pieces, castling, en passant, promotion, check/checkmate/stalemate, repetition, 50-move, insufficient material |
| 囲碁 / igo / Go | Perfect | 9×9/19×19, flood-fill captures, ko rule, suicide, territory scoring |
| Texas Hold'em | Imperfect | Betting FSM, 7-card hand evaluator, server deal/burn/reveal phases, showdown with pot distribution |
| Hanabi™ | Imperfect | Cooperative, reverse hidden info (see others, not yourself), constrained clues |
| Mafia de Cuba™ | Imperfect | A box of diamonds passes round; each take is secret, their sum is public and exact, and the box is visible only to whoever holds it |
| Pit™ | Imperfect | Real-time commodity trading. Server-only by design: offers match by arrival and the first bell wins |
| Hex Wargame | Perfect | 20×15 hex grid, mixed terrain, CRT combat, zones of control, IGOUGO phases, Felt extensions |

The full catalog, with every game and what each one exercises, is in
[docs/games.md](docs/games.md). Several games were added specifically to
exercise trust shapes the rest of the catalog never asked for: secret roles
and ballots, an aggregate over secret inputs, a deck hidden from its own
owner, a hand that passes between players, a quantity that grows by an
amount nobody else can see, and one game that cannot be played without a
trusted server.

## Component registry

Reusable component definitions live in `registry/` and are referenced by
identifier, so a client caches them once and renders any game that uses
them.

- **Cards** — French 52/54/32/36, German 36, Swiss-German 36, Spanish 40/48, Italian 40, Tarot 78, Hanafuda 48, Mamluk 52
- **Dice** — d2 (coin), d4, d6, d8, d10, d12, d20, d100, Fudge/FATE, direction, color
- **Pieces** — Chess, Go stones, Xiangqi, Shogi, Janggi, Checkers, Backgammon
- **Boards** — Chess 8×8, Go 19/13/9, Backgammon, Xiangqi, Hex 11, Cribbage, Checkers
- **Tiles** — Dominoes (double-six/nine/twelve), Mahjong 144/136, English letter tiles
- **Tokens** — Poker chips, meeples, resource cubes, victory points

## Why this didn't already exist

Four communities each solved their slice of the problem, then stopped.

**The AI researchers** (Stanford, Maastricht, Wrocław) built declarative
game languages: GDL (spec LG-2006-01, rev. 2008; competition 2005), Ludii
(Digital Ludeme Project 2018–2023, 1,621 games in its library), Regular
Boardgames (2019). They proved you can describe game rules formally enough
for machine reasoning, and their hidden-state models are *more* expressive
than this one, not less. GDL-II's `sees(?role, ?percept)` is arbitrary
logic over state where Baize's visibility is a label on a zone, and Ludii's
`hiddenData` hides seven attributes independently, per site, per player.
Ludii has a GUI and real players.

What none of them has is an **untrusted** evaluator. GDL-II names its
authority explicitly — a Game Controller that "knows all moves and hence
can always compute all percepts" — and assumes it is honest. No GDL variant
models that authority as dishonest, compromised or adversarial; there is no
adversary anywhere in the semantics, because in a competition the referee
is the organiser's own program. So there is no client/server split, no
statement of who may be *trusted* to compute a percept, and no network
protocol.

**The platform operators** (Board Game Arena, 1,474 games, Asmodee-owned
since 2021) built game servers with full rules enforcement. But every game
is an imperative PHP module plus a hand-written JS/TS client against a
proprietary framework. The rules live in server code, not in a portable
description. BGA does have client-side validation — `checkAction()` and
client states resolve multi-step interactions locally — but it is
duplicated by hand, per game, rather than derived from one declaration, and
the server stays authoritative. You cannot play offline, and you cannot
take your game to another platform.

**The tabletop simulators** (Vassal, Tabletop Simulator, Screentop.gg)
built shared digital surfaces. Vassal has been battle-tested since 2003
with sophisticated component models. Tabletop Simulator lets you flip
tables in VR. But none of them enforce rules: they are shared whiteboards
where players self-police. You cannot run a rated tournament on a system
that cannot detect an illegal move.

**The component catalogers** (The Game Crafter, Tabletopia) built
exhaustive taxonomies of physical pieces — around 2,900 catalogued parts,
real-world dimensions, 3D rendering to scale. But they describe *things*,
not *rules*. A catalog entry for a chess pawn tells you it is 34mm tall. It
does not tell you that it moves forward one square, captures diagonally,
promotes on the eighth rank, and can be taken en passant.

The gap is in the middle. Nobody combined declarative rules, an explicit
client/server trust boundary, a visibility model, a component ontology and
a network protocol into one system. The nearest neighbour is not a game
system at all: Viaduct (PLDI 2021) compiles information-flow policies into
protocol choices — MPC, ZK proofs, commitments — which is what this project
does by hand when it maps a zone declaration onto a cryptographic profile.

Baize takes GDL's relational state model and GDL-II's visibility tiers,
Ludii's composable movement primitives, TAG's component taxonomy, BGA's
static-material/dynamic-state separation, and Screentop's instantiation
hierarchy. What it adds is the piece none of them had: an **authority
declaration** that tells clients what they can validate locally and servers
what they must enforce. That is the contribution.
[docs/prior-art.md](docs/prior-art.md) has the comparison in full,
including the axes on which the other systems are ahead.

The idea is older than any of these systems. In 1991 the author played
RoboRally — a board game where players secretly program robot movements and
the board then resolves them simultaneously — and tried to write an
internet multiplayer version that could run itself. The game had
declarative movement (programmed cards), hidden simultaneous actions
(sealed orders) and deterministic resolution (conveyor belts, lasers,
pits). It was begging for a server that understood the rules. The
technology wasn't there: TCP/IP was exotic, browsers didn't exist, and "run
the same logic on client and server" meant shipping C source. Thirty-five
years later every missing piece — WebSocket, WASM, JSON Schema, Web
Components — is a baseline platform feature, and the four communities that
each solved a quarter of the problem have published enough prior art to
borrow from.

## Build it

```bash
cd engine && cargo test     # Rust engine
cd python && python3 -m pytest tests/ -v
cd felt   && cargo test     # Felt compiler
cd server && cargo test

cd server && cargo run      # listens on [::]:8080; serves client/dist if built
cd client && npm ci && npm test && npx tsc --noEmit && npm run build
```

### HTTP

| | |
|---|---|
| `GET /health` | liveness; answers `ok` |
| `GET /games` | the catalog: name, file and player count |
| `GET /games/{file}` | one game definition |
| `POST /rooms` | create a room from a definition in the body |
| `GET /rooms` | open rooms |
| `GET /rooms/{id}` | one room: seats, phase, randomness commitment |
| `GET /rooms/{id}/definition` | the rules that room is played by |
| `GET /ws/{id}` | play, over a WebSocket |

Everything else is the web client: `/` is the lobby, `/game/{room_id}` is a
table. When `client/dist` has not been built, `/` answers with this list
instead.

## Layout

```
schema/          JSON Schema definitions (draft 2020-12)
games/           Reference game definitions
registry/        Reusable component definitions
engine/          Rust core engine (native + WASM via wasm-bindgen)
python/          Python reference implementation (3.12+, strict mypy)
server/          Axum WebSocket game server
felt/            Felt language compiler
client/          TypeScript Web Components
tests/vectors/   Cross-implementation test vectors
docs/            Design, specifications, guides and bindings
scripts/         Container smoke test, dependency audit, fuzzing
```

## Documentation

| | |
|---|---|
| [docs/design.md](docs/design.md) | Architecture, trust boundaries, decided and open questions |
| [docs/games.md](docs/games.md) | The full game catalog |
| [docs/prior-art.md](docs/prior-art.md) | Survey of existing systems and what Baize borrows from each |
| [docs/prfaq.md](docs/prfaq.md) | Product vision and aspirational roadmap |
| [docs/spec/examples.md](docs/spec/examples.md) | Worked schema examples: chess, poker, Carcassonne, Battleship, tic-tac-toe |
| [docs/spec/components.md](docs/spec/components.md) | Standard component registry specification |
| [docs/spec/presentation.md](docs/spec/presentation.md) | How a game is shown: the declaration both clients read |
| [docs/spec/perturber.md](docs/spec/perturber.md) | The perturber effect language |
| [docs/spec/felt.md](docs/spec/felt.md) | The Felt language specification |
| [docs/guides/ai-player.md](docs/guides/ai-player.md) | Reading a definition, connecting, and playing well |
| [docs/bindings/jmap-scene.md](docs/bindings/jmap-scene.md) | Optional binding to JMAP Scene (the view) |
| [docs/bindings/mls.md](docs/bindings/mls.md) | Optional binding to MLS zero-trust services (the trust provider) |

## License

| What | License | Share source? |
|------|---------|--------------|
| Game schema and JSON definitions | CC-BY-SA 4.0 | Attribution and share-alike |
| Engine embedded in your game client | MIT | No |
| Engine embedded in your mobile app | MIT | No |
| WASM module loaded in a browser | MIT | No |
| Reference server code and all derivatives | AGPL-3.0 | Yes |

The AGPL applies to the reference server (`server/`) and anything derived
from it. If you build a game server on this code — fork it, wrap it, or
deploy it as a service — you must share your server source. That is
deliberate: the server holds hidden state and enforces trust, so players
deserve to be able to verify it.

The engine and client libraries are MIT. Embed them anywhere.

**Your game definitions** are yours to license however you like. CC-BY-SA
or something similarly permissive is the sensible choice, since a client
has to fetch and parse your definition to play your game.
