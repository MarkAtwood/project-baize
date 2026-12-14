# Presentation

How a game is shown. This is the declaration both clients read, so that the
web client and the Flutter client do not each invent their own conventions
and then disagree about where a hand goes.

Everything here is optional, and so is every field in it. A definition with
no `presentation` still plays, and a client that ignores the block still
renders correctly — less prettily. That is deliberate and is the constraint
the whole design is built around: **presentation must never become a second
place where a game is partly defined.** If a fact matters to play, it belongs
in the rules; if it only matters to looks, it belongs here.

## The invariant that matters

Nothing in this block may decide what a player is allowed to see.

Visibility is the zone's, and the engine enforces it: `filter_for_viewer`
runs before a client is handed anything, in both engines, driven by the same
shared vectors. A client renders from the state it was served, which for a
hidden zone is a count and nothing else. So a presentation block cannot leak
what the filter removed — there is nothing left in hand to leak.

This is why `faces` is safe. A face-down card declares a back, but the back is
not what keeps the secret: a face-down component in a *public* zone is visible
to everyone, by design, and a client drawing a pretty back over it would be
lying. What is secret lives in a hidden or private zone, and it is gone from
the state before a renderer sees it.

A renderer that needs state the viewer was not served is asking the wrong
question.

## Layout: where a zone sits

Boards already describe themselves. A zone declares `dimensions`,
`intersections`, `nodes`, `edges`, `adjacency`, `lanes`, `points`,
`star_points`, `valid_cells` and `labels` — the geometry has been in the
schema all along. What was missing was never the shape of a board; it was
**where the board sits relative to everything else on the table**, and how a
container with no geometry of its own arranges what it holds.

```json
"table": {
  "board":  { "at": [0, 0, 8, 8],     "arrange": "sites" },
  "deck":   { "at": [8.5, 3, 1, 1.5], "arrange": "pile" },
  "hand":   { "at": [3, 6, 3, 1.5],   "arrange": "fan", "seat": "self" }
}
```

`at` is `[x, y, width, height]` in **table units**: an arbitrary grid the
client scales to the viewport. They fix relative placement and proportion,
never pixels. A zone left out of the table is the client's to place however
it likes, so a partial table is valid and useful — place the board and let
the hand fall where the viewport wants it.

`arrange` says how contents sit inside the box. `sites` places them at the
coordinates the zone's own geometry already defines and is right for any
board. The rest are for containers: `fan` is a held hand, `pile` a stack
showing only its top, `spread` an overlapping row where every component stays
partly visible, and `row`, `column` and `grid` mean what they say.

`seat` says whose instance of a per-player zone a placement describes, read
from the viewer's chair: `self`, `opponents`, or a named player or group. It
is rejected on a zone that is not `per_player`, because naming a seat there
means the author believed there was one per player and something else in the
file is wrong.

### Boards that are pictures

Not every board is a tiling. Scotland Yard is a map of London and Fury of
Dracula is a map of Europe, and no generator produces either.

```json
"board": {
  "at": [0, 0, 10, 8],
  "image": "map.svg",
  "sites": { "london": [3.5, 2.0], "dover": [4.25, 3.5] }
}
```

Declare the picture and the coordinates of the sites that need fixing. The
engine never loads the image; it is a string it passes through. This is the
escape hatch a purist design would omit, and it is the thing that makes most
games published since 1960 possible at all.

## Appearance: what a component looks like

Every piece in every game reduces to a shape bearing a mark.

```json
"appearance": {
  "king": { "shape": "circle", "fill": "owner", "glyph": "♚" }
}
```

`fill` of `"owner"` takes the owning player's seat colour, which is how one
declaration serves every player's pieces. A `glyph` is drawn, not loaded, so
it costs no asset: a chess set is six declarations and no art. `label` is
secondary text for a point value or a cost, and a reference in braces such as
`{value}` is substituted from the component's properties.

`faces` gives appearance per facing, each entry overriding the fields it
names. That is how one card declaration carries both a face and the back that
every card in the deck shares:

```json
"card": {
  "shape": "rounded_rect", "fill": "#f3ead8", "label": "{value}",
  "faces": { "face_down": { "fill": "#7a2d3f", "label": "" } }
}
```

### Costing nothing: physical form

A component may name a manufacturing form factor from the catalogue in
[docs/spec/components.md](docs/spec/components.md):

```json
"card": { "physical_form": "poker_card" }
```

A client uses the millimetres to size and proportion it. This is the cheapest
way to make a game look like itself: a 63x88mm card drawn at that proportion
reads as a card with no art and no appearance block at all. Print-and-play
and manufacturing export use the same dimensions.

`physical_form` was documented in docs/spec/components.md for a long time before any
schema carried it. Because `component` has permissive `additionalProperties`,
a game that wrote one validated and was silently ignored — the worst failure
mode available, since it looks supported and does nothing. It is now parsed,
emitted and checked in both engines.

## Style: the family, not the art

```json
"style": "chess"
```

Most board games fall into a few visual families, so a game names one instead
of describing itself. The name refers to a preset the client ships, not art
this definition carries. `plain` is the default and always available: shapes,
colours and glyphs, with no themed assets to ship or to miss.

The point of a style vocabulary is that a catalogue this size does not
need as many sets of art.
They need about eight families and a tint rule.

## Interaction: legality is not interaction

The engine says which moves are allowed. It never says what the player does
with their hands to express one, and those are different questions: "build a
settlement at X paying Y" is one legal action and three separate choices.

```json
"interaction": {
  "gestures": { "hand": "drag_or_tap", "played": "none" },
  "sequences": {
    "play_card": [
      { "pick": "component", "from": "hand", "prompt": "Which card?" },
      { "pick": "player", "optional": true, "prompt": "Against whom?" },
      { "pick": "option", "options": ["2", "3"], "optional": true }
    ]
  }
}
```

`gestures` says what a zone affords; `none` marks a zone that is shown but
never touched, such as a score track. `sequences` gives the picks that build
an action no single gesture expresses. A client walks them in order, holding
its own interaction state as it goes, and submits the action once at the end.

A `pick` of `component` needs a `from` zone and a `pick` of `site` needs an
`in` zone; both are checked, as is an `option` pick that offers no options
and a `number` range that runs backwards.

## What is checked, and why here

A presentation block changes no rule, so a mistake in one cannot corrupt a
game. It can only fail to draw — silently, in a client nobody is watching
with a debugger. That is the argument for validating it at load rather than
leaving it to each renderer: a misspelled zone name should be caught once,
when the definition is read, and not become a blank corner of a board in two
clients independently.

Both engines reject, with the same messages:

- a `table` entry, gesture or input step naming a zone that is not declared
- an `appearance` describing a component that is not declared
- an `at` that is not four finite numbers, or whose width or height is not
  positive
- a `sites` entry that is not a finite `[x, y]`
- a `seat` on a zone that is not `per_player`, or one naming neither `self`,
  `opponents`, a declared player, nor a declared group
- an empty input sequence, a `component` pick with no `from`, a `site` pick
  with no `in`, an `option` pick with no options, a backwards `range`

The schema additionally rejects an unknown `style`, `arrange`, `shape`,
`gesture`, `pick` or `physical_form`, since those are enumerations.

## Where it is used

Two definitions in the corpus carry a presentation block, chosen so that
between them they exercise every part of it:

- **`games/chess.json`** — a style, a board placed with `sites`, and six
  components given Unicode glyphs. No assets, no images, no sequences.
- **`games/love-letter.json`** — five zones placed including a fanned
  private hand and an opponent's spread, a card with a face and a shared
  back, a counter shown but not touched, and a three-step play sequence with
  two optional picks.

Every other game declares no presentation and renders from `plain`.

## What this does not do

It does not render anything. There is no layout engine here, no asset
pipeline, and no animation model. What exists is the declaration the
renderers agree on.

Two things are known to be missing and are not pretended otherwise. There is
no **reveal semantics**: when a commit-reveal opens, a client should be able
to show that a value was fixed in advance and is only now being read, and
arguably a client-verifiable move should look different from a
server-asserted one. Nothing in the prior art models this, because nothing
else has the trust tiers; it is design work, not borrowing. And there is no
**animation or transition declaration**: a card moving from deck to hand is
one state delta, and whether it flies, flips or simply appears is undeclared.
