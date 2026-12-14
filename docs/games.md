# Game Catalog

Reference game definitions in `games/`, spanning the complexity spectrum
from a nine-cell grid to a four-faction asymmetric wargame. Two further
entries are planned and marked as such.

Game rules are not subject to intellectual property protection. All
trademarked names are used here in their descriptive sense, to identify the
games whose rules are implemented, and not to imply endorsement or
affiliation. ™ marks identify trademarks of their respective owners.

| Game | Information | Notable features |
|------|------------|-----------------|
| Tic-Tac-Toe | Perfect | Simplest definition; library CEL expressions; zero server authority |
| Abalone™ | Perfect | 61-cell hex, push chains of marbles off the edge |
| Azul™ | Imperfect | Factory tile drafting, pattern building, adjacency scoring |
| Backgammon | Perfect + random | 24-point track, hitting/bar, re-entry, bearing off, doubles |
| Bao la Kiswahili | Perfect | 4×8 board (32 pits), 64 seeds, namua/mtaji phases, relay sowing, kula capture — most complex mancala variant |
| Battleship™ | Imperfect | Hidden ship placement, multi-cell spans, hit/miss/sunk tracking |
| Blokus™ | Perfect | 20×20 grid, 21 polyomino shapes, rotation/flip, corner-only adjacency |
| Bridge | Imperfect | 4-player partnership, auction bidding, dummy hand exposure, trick-taking |
| Carcassonne™ | Imperfect | 72 tiles with edge matching, meeple placement, city/road/monastery/field scoring via WASM extension |
| Cheat | Imperfect | Face-down plays with a claimed rank; a challenge opens exactly that play and the loser takes the pile |
| Checkers | Perfect | Hop captures, multi-jump chains, mandatory captures, king promotion |
| Chess | Perfect | All pieces, castling, en passant, promotion, check/checkmate/stalemate, repetition, 50-move, insufficient material |
| Chickenfoot Dominoes | Imperfect | Dynamic graph branching layout, double-nine set, chickenfoot fork rule |
| Sternhalma / Chinese Checkers | Perfect | 121-position hexagram via valid_cells mask, hex_6 adjacency, step/hop, multi-hop chains |
| Cold Hands with a Draw | Imperfect | Five-card draw, no betting; the stake is eight worn garments in four covered pairs, so a forfeit is a choice constrained by a partial order rather than a counter |
| Cluedo / Clue™ | Imperfect | 9 rooms + hallways graph, hidden envelope, deduction, secret passages |
| Colossal Cave Adventure | Perfect | 17-room graph text adventure, obstacles, treasures, single player |
| Colossal Cave Adventure (350) | Perfect | 46-room expanded version, lamp battery, darkness, 10 treasures, 350 points |
| Connect Four™ | Perfect | 7×6 grid, gravity drop placement, CEL `lines_4` window detection |
| Coup™ | Imperfect | 15-card influence deck, claim/challenge/block windows, one card revealed in public and redrawn from the deck |
| Cribbage | Imperfect | Pegging phase (running total to 31), combinatorial hand scoring, pegboard |
| Diplomacy™ | Imperfect | 12 territories, simultaneous secret orders, support/strength resolution |
| Dominion™ | Imperfect | Deck-builder: a per-player draw pile hidden from its own owner, public supply piles, reshuffle on exhaustion |
| Dominoes | Imperfect | 28 tiles (double-six), chain topology, end matching |
| Dots and Boxes | Perfect | Dot grid, edges as playable positions, box completion, chain reactions |
| Dudo | Imperfect | *Planned ([#4](https://github.com/MarkAtwood/project-baize/issues/4))* — ancestor of Liar's Dice; aces wild, palifico rounds, calza (exact) calls |
| Fury of Dracula™ | Imperfect | Hidden movement on European map, asymmetric teams, trail mechanic, day/night cycle |
| Gin Rummy | Imperfect | Deadwood optimization, knocking, undercut, layoff |
| 囲碁 / igo / Go | Perfect | 9×9/19×19, flood-fill captures, ko rule, suicide, territory scoring |
| Hanabi™ | Imperfect | Cooperative, reverse hidden info (see others not yourself), constrained clues |
| Hearts | Imperfect | 4-player trick avoidance, shoot-the-moon gambit, card passing |
| Hex | Perfect | Hex grid, 6-neighbor adjacency, BFS edge-to-edge connectivity win |
| Hex Wargame | Perfect | 20×15 hex grid, mixed terrain (cell_properties), CRT combat, ZOC, IGOUGO phases, Felt wargame extensions |
| High Card | Imperfect | Deck shuffle/deal pipeline, private hands, rank comparison |
| Hive™ | Perfect | Boardless — pieces form the board, insect movement, one-hive rule |
| Indian Poker | Imperfect | One card per player held face out — everyone sees it except its holder; betting rounds and a showdown |
| Infinite Go | Perfect | Unbounded sparse board, superko rule, capture-only scoring |
| Liar's Dice | Imperfect | Hidden per-player dice, escalating bids, challenge/reveal, elimination |
| Love Letter™ | Imperfect | 16 cards: guess a hand (Guard), look at one (Priest), compare two in secret (Baron), swap hands (King) |
| Mafia de Cuba™ | Imperfect | A box of diamonds passes round; each take is secret, their sum is public and exact, and the box is visible only to whoever holds it |
| 麻雀 / mājan / Mahjong™ | Imperfect | 4-player, 136 tiles, interrupt claiming (chi/pon/ron), yaku scoring |
| Mancala | Perfect | 14 pits, seed-sowing distribution, captures, extra turns |
| Mastermind™ | Imperfect | Code-breaking, structured feedback (black/white pegs), information-theoretic deduction |
| Modern Art™ | Imperfect | Five auction types over hidden hands and private money, artist price board, four scoring rounds |
| मोक्षपट / mokṣapaṭa / Moksha Patam | Perfect + random | *Planned ([#5](https://github.com/MarkAtwood/project-baize/issues/5))* — ancestor of Snakes & Ladders; named virtue/vice squares, 72/84/100-square traditional boards, moksha goal |
| Nim | Perfect | Multiple heaps, Sprague-Grundy theory, mathematically solved |
| Nine Men's Morris | Perfect | 24 intersections, phase transition (place → slide), mill captures, flying |
| Ogre™ | Perfect | 22×15 hex wargame, Ogre Mk III subsystem targeting, CRT combat, GEV hit-and-run, overrun |
| Othello™ / Reversi | Perfect | 8-direction bracket flipping, legal move detection, disc count scoring |
| Oware | Perfect | 2×6 board, 48 seeds, counter-clockwise sowing, chain capture (2 or 3), grand slam protection — international tournament variant |
| Pandemic™ | Imperfect | Cooperative, 12 cities, disease cubes, outbreaks, cure mechanics |
| Pig | Perfect + random | Push-your-luck dice, multi-action turns, counter-based scoring |
| Pit™ | Imperfect | Real-time commodity trading. Server-only by design: offers match by arrival and the first bell wins |
| Blokus Trigon™ | Perfect | 486-cell hex triangular grid, D6 symmetry, 22 polyiamond pieces |
| Funkenschlag / Power Grid™ | Imperfect | City network graph, auction economy, resource market, Dijkstra path costs |
| Quarto™ | Perfect | 4×4, opponent chooses your piece, 4-in-a-row by shared property |
| Red-Black | Imperfect | A secret colour each round, payoff from the counts alone; the one game whose only trust need is an aggregate |
| The Resistance: Avalon™ | Imperfect | Secret roles, team votes revealed with their authors, mission cards counted without them, assassin endgame |
| La Conquête du Monde / Risk™ | Imperfect | 12 territories, 3 continents, dice combat, reinforcement/fortification phases |
| Rock Paper Scissors | Imperfect | Simultaneous phases, commit-reveal (SHA-256), best-of-3 |
| Root™ | Imperfect | Four asymmetric factions, each with its own phases (birdsong/daylight/evening); clearing control, the Eyrie's decree, crafting, hidden quest deck |
| Bűvös kocka / Rubik's Cube™ | Perfect | Single-player puzzle, 6-zone cycle perturbers, solved-state CEL |
| Scotland Yard™ | Imperfect | 20-location transit network, hidden Mr. X movement, reveal turns |
| Scrabble™ | Imperfect | 15×15 premium grid, dictionary validation, cross-word formation |
| 𓊃𓈖𓏏𓏠 / znt / Senet | Perfect + random | 30-square S-track, casting sticks, 5 special squares, swap capture, bearing off — ancient Egypt (~3100 BCE) |
| Die Siedler von Catan / Settlers of Catan™ | Imperfect | 7-hex resource map, graph settlement placement, dice production, bank trading, face-down victory point cards |
| 将棋 / shōgi / Japanese Chess | Perfect | 9×9, piece drops (captured pieces return to play), directional movement, promotion |
| Skip-Bo™ | Imperfect | 162-card sequential building piles, stockpile race, wild cards, 4 personal discard stacks, 2-6 players |
| Snakes & Ladders | Perfect + random | TrackZone, d6 dice, snake/ladder triggered effects, bounce-back |
| Spades | Imperfect | 4-player partnership trick-taking, contract bidding, nil and blind-nil contracts, sandbag penalties |
| Stratego™ | Imperfect | 10×10, hidden piece ranks, simultaneous placement, combat reveal |
| Sushi Go™ | Imperfect | Simultaneous pick, then the whole hand passes to the next player; set-collection scoring over public tableaux |
| Texas Hold'em | Imperfect | Betting FSM, hand evaluator (7-card best-of-21), server deal/burn/reveal phases, showdown with pot distribution |
| Ticket to Ride™ | Imperfect | 11-city route network, train card deck, route claiming/scoring, secret destination tickets that score up or down at the end |
| Triangle Dominoes | Imperfect | Triangular tiles on sparse hex grid, edge matching, region scoring |
| Uno™ | Imperfect | 108-card color-matching, Skip/Reverse/Draw Two/Wild effects, direction reversal, 2-10 players |
| Werewolf | Imperfect | Night actions with private results (the seer's look), secret lynch ballot, roles revealed on death |
| 象棋 / xiàngqí / Chinese Chess | Perfect | 9×10, river/palace constraints, cannon jump-capture, flying general |
| Yahtzee™ | Perfect + random | 5d6, keep/re-roll, 13 scoring categories, upper bonus |
| Zendo™ | Imperfect | A hidden rule dealt from a deck of machine-checkable predicates, public koans, guessing stones |
| Global Thermonuclear War | Imperfect | 40 cities (20/side), ICBM/SLBM/bomber allocation, ABM defense, simultaneous sealed orders, commit-reveal launch, mutual destruction. A strange game. |