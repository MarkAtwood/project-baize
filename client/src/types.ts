// TypeScript types derived from Baize JSON schemas:
//   schema/game-definition.schema.json
//   schema/game-state.schema.json
//   schema/move-action.schema.json

// ---------------------------------------------------------------------------
// Game Definition (Tier 1 — declarative, parsed not executed)
// ---------------------------------------------------------------------------

export interface GameDefinition {
  readonly game: GameMetadata;
  readonly zones: Record<string, Zone>;
  readonly components: Record<string, Component>;
  readonly turn_order: TurnOrder;
  readonly phases?: readonly Phase[];
  readonly rules?: Record<string, Rule>;
  readonly library?: Record<string, LibraryEntry>;
  readonly end_conditions: readonly EndCondition[];
  readonly authority: Authority;
  readonly wasm_module?: string;
  readonly notation?: NotationSpec;
  readonly hand_rankings?: readonly string[];
  readonly betting_round?: BettingRound;
  readonly partnerships?: ReadonlyArray<readonly string[]>;
  readonly visibility_transitions?: readonly VisibilityTransition[];
  /** Audiences that are not seats. A zone private to one is served to
   * nobody, so do not expect its contents. */
  readonly groups?: Record<string, Group>;
  /** How to show the game. Optional, and ignoring it still renders
   * correctly -- less prettily. */
  readonly presentation?: Presentation;
}

export type FogState = "unexplored" | "visible" | "fogged";

export interface FogOfWarConfig {
  readonly vision_range?: number;
  readonly default_state?: FogState;
  readonly remember_terrain?: boolean;
}

/** How a group's membership is fixed; see {@link Group}. */
export type GroupMembership = "secret" | "holder";

/**
 * A named audience that is not a seat.
 *
 * A zone private to a group arrives redacted for every player, including
 * members of the group: this engine cannot resolve the audience, and says so
 * rather than guessing. Render such a zone as present and unreadable.
 *
 * - `secret`: membership is fixed by hidden state and is itself a secret.
 *   Who the spies are is the thing the roster hides.
 * - `holder`: membership follows whoever currently holds a component, so the
 *   audience changes hands with it.
 */
export interface Group {
  readonly membership: GroupMembership;
  /** The zone whose contents fix who belongs to this group. */
  readonly determined_by: string;
  readonly note?: string;
}

/** The visual family a game belongs to, naming a preset the client ships
 * rather than art the definition carries. `plain` is the default and always
 * available: shapes, colours and glyphs, with no themed assets to miss. */
export type Style =
  | "plain"
  | "chess"
  | "go"
  | "cards"
  | "hex"
  | "mancala"
  | "track"
  | "tiles";

/** How a zone's contents are laid out within its box. `sites` places
 * components at the coordinates the zone's own geometry already defines --
 * dimensions, nodes, points, lanes -- and is right for any board. The rest
 * are for containers with no geometry of their own. */
export type Arrange =
  | "sites"
  | "fan"
  | "row"
  | "column"
  | "pile"
  | "spread"
  | "grid";

export type Shape =
  | "circle"
  | "square"
  | "rounded_rect"
  | "hexagon"
  | "meeple"
  | "disc"
  | "cube"
  | "cylinder"
  | "standee"
  | "custom";

/** The name of a manufacturing form factor in docs/spec/components.md's catalogue,
 * whose real-world dimensions a client uses for size and proportion. The
 * dimensions themselves are {@link PhysicalForm}. */
export type PhysicalFormName =
  | "poker_card"
  | "bridge_card"
  | "tarot_card"
  | "mini_card"
  | "square_tile"
  | "hex_tile"
  | "large_tile"
  | "meeple"
  | "disc_small"
  | "disc_large"
  | "cube_8mm"
  | "cube_10mm"
  | "pawn_cone"
  | "standee_small"
  | "standee_large"
  | "d4_standard"
  | "d6_standard"
  | "d8_standard"
  | "d10_standard"
  | "d12_standard"
  | "d20_standard"
  | "d6_large"
  | "token_round"
  | "coin_metal";

export type Gesture = "tap" | "drag" | "drag_or_tap" | "none";

export type Pick =
  | "component"
  | "site"
  | "zone"
  | "player"
  | "number"
  | "option";

/** What one component looks like: the glyph primitive, which every piece in
 * every game reduces to.
 *
 * A component with no appearance is drawn from its `physical_form` and
 * `component_type`, so an undecorated game still looks like a game. */
export interface Appearance {
  readonly shape?: Shape;
  /** A CSS colour, or `"owner"` to take the owning player's seat colour,
   * which is how one declaration serves every player's pieces. */
  readonly fill?: string;
  readonly stroke?: string;
  /** A character, which may be any Unicode symbol, or a named symbol the
   * client ships. Text is drawn, not loaded, so a glyph costs no asset. */
  readonly glyph?: string;
  readonly glyph_color?: string;
  /** Secondary text, smaller than the glyph. A reference in braces such as
   * `{points}` is substituted from the component's properties. */
  readonly label?: string;
  readonly scale?: number;
  /** Resolved against the game's asset directory. Fall back to the primitive
   * when it cannot be resolved: a definition naming assets it does not ship
   * still plays. */
  readonly asset?: string;
  /** Appearance per facing, each overriding the fields it names: one card
   * declaration carrying both a face and the back every card shares.
   *
   * Facing decides nothing about visibility. A face-down component in a
   * public zone is visible to everyone, so draw the back without relying on
   * it to keep a secret -- what is secret is in a hidden or private zone and
   * the server's filter already removed it before you were served. */
  readonly faces?: Readonly<Record<string, Appearance>>;
  readonly note?: string;
}

/** Where one zone sits on the table, and how its contents sit inside it. */
export interface ZoneLayout {
  /** `[x, y, width, height]` in table units: an arbitrary grid you scale to
   * the viewport. These fix relative placement and proportion, never pixels. */
  readonly at?: readonly number[];
  readonly arrange?: Arrange;
  /** Whose instance of a per-player zone this describes, from the viewer's
   * seat: `"self"`, `"opponents"`, or a declared player or group. */
  readonly seat?: string;
  /** A board image this zone is drawn on, for geometry that is a picture
   * rather than a tiling. Resolved against the game's asset directory. */
  readonly image?: string;
  /** Explicit `[x, y]` for named sites, for geometry no tiling generates. */
  readonly sites?: Readonly<Record<string, readonly number[]>>;
  /** Draw order among overlapping zones, higher in front. Default 0. */
  readonly z?: number;
  readonly label?: string;
  readonly note?: string;
}

/** One pick in a multi-step action: what the player chooses, and where from. */
export interface InputStep {
  readonly pick: Pick;
  /** The zone a component is picked from. Present when `pick` is
   * `"component"`. */
  readonly from?: string;
  /** The zone a site is picked in. Present when `pick` is `"site"`. */
  readonly in?: string;
  readonly options?: readonly string[];
  /** `[minimum, maximum]` when `pick` is `"number"`. */
  readonly range?: readonly number[];
  readonly optional?: boolean;
  readonly prompt?: string;
}

/** How moves are entered. Legality is not interaction: the engine says which
 * moves are allowed, and this says what the player does with their hands to
 * express one. */
export interface Interaction {
  /** The gesture a zone affords, keyed by zone name. */
  readonly gestures?: Readonly<Record<string, Gesture>>;
  /** For an action no single gesture expresses, the picks that build it.
   * Walk them in order, hold your own state as you go, and submit once. */
  readonly sequences?: Readonly<Record<string, readonly InputStep[]>>;
}

/** How to show the game.
 *
 * Every field is advice about appearance. None of it is rule state, and none
 * of it decides what a player may see: that is the zone's visibility,
 * enforced on the server before you are served anything. You render from the
 * state you were given, which for a hidden zone is a count and nothing else,
 * so nothing here can leak what the filter removed -- there is nothing left
 * in hand to leak. A renderer that needs state the viewer was not served is
 * asking the wrong question.
 *
 * The whole block is optional, and so is every field. A definition without
 * one still plays, and a client that ignores one still renders correctly, if
 * less prettily. Presentation must never become a second place where a game
 * is partly defined. */
export interface Presentation {
  readonly style?: Style;
  /** Where each zone sits, keyed by zone name. A zone left out is yours to
   * place however you like, so a partial table is valid and useful. */
  readonly table?: Readonly<Record<string, ZoneLayout>>;
  /** How components look, keyed by component name. */
  readonly appearance?: Readonly<Record<string, Appearance>>;
  readonly interaction?: Interaction;
}

export interface VisibilityTransition {
  readonly zone: string;
  readonly player?: string;
  readonly new_visibility: "public" | "hidden";
  /** A note on what happens at that phase boundary. Not evaluated. */
  readonly trigger?: string;
  /** Required: a transition is applied when this phase is entered, and at
   * no other time, so one without a phase could never fire. */
  readonly phase: string;
}

export interface GameMetadata {
  readonly name: string;
  readonly players: readonly string[] | PlayerRange;
  readonly information?: "perfect" | "imperfect";
  /**
   * Prose about the game as a whole: what the definition simplifies, and
   * what it cannot yet say.
   */
  readonly note?: string;
}

export interface PlayerRange {
  readonly min: number;
  readonly max: number;
}

export interface LibraryEntry {
  readonly expression?: string;
  readonly effect?: Effect;
  readonly description?: string;
}

export interface NotationSpec {
  readonly piece_symbols?: Record<string, string>;
  readonly capture_marker?: string;
  readonly disambiguation?: string;
}

export type Visibility = "public" | "hidden" | { readonly private: string };

export type ZoneType =
  | "grid"
  | "hex_grid"
  | "graph"
  | "ordered_stack"
  | "set"
  | "queue"
  | "single_slot"
  | "track"
  | "counter";

export interface Zone {
  readonly zone_type: ZoneType;
  readonly visibility: Visibility;
  readonly per_player?: boolean;
  readonly capacity?: number | "unlimited";
  readonly dimensions?: readonly [number, number] | number;
  readonly intersections?: boolean;
  readonly labels?: {
    readonly files?: readonly string[];
    readonly ranks?: readonly (string | number)[];
  };
  readonly coloring?: string;
  readonly adjacency?: "orthogonal_4" | "orthogonal_8" | "hex_6";
  readonly star_points?: ReadonlyArray<readonly [number, number]>;
  readonly draw_visibility?: Visibility;
  readonly dynamic?: boolean;
  readonly length?: number;
  readonly lanes?: string;
  readonly points?: number;
  readonly connectivity?: number;
  readonly edge_ownership?: Record<string, unknown>;
  readonly cell_type?: string;
  readonly direction?: string;
  readonly valid_cells?: ReadonlyArray<readonly [number, number]>;
  readonly stacking_limit?: number;
  readonly storage?: "dense" | "sparse";
  readonly fog_of_war?: FogOfWarConfig;
  readonly nodes?: readonly string[];
  readonly edges?: ReadonlyArray<readonly [string, string]>;
  readonly node_properties?: Record<string, Record<string, unknown>>;
  readonly cell_properties?: Record<string, Record<string, unknown>>;
  readonly note?: string;
}

export type MovementPrimitive =
  | "step"
  | "slide"
  | "hop"
  | "leap"
  | "place"
  | "draw"
  | "move_to"
  | "swap"
  | "remove"
  | "promote"
  | "flip"
  | "castle";

export type Direction =
  | "orthogonal"
  | "diagonal"
  | "adjacent"
  | "forward"
  | "forward_diagonal"
  | "backward"
  | "backward_diagonal"
  | readonly ("orthogonal" | "diagonal")[]
  | string;

export interface Movement {
  readonly primitive: MovementPrimitive;
  readonly direction?: Direction;
  readonly distance?: number;
  readonly dx?: number;
  readonly dy?: number;
  readonly target_zone?: string;
  readonly condition?: string;
  readonly repeat?: number | { readonly min: number; readonly max: number } | "unlimited";
  readonly after?: readonly string[];
  readonly side?: "kingside" | "queenside";
  readonly over?: number;
}

export interface Component {
  readonly registry?: string;
  readonly extends?: string;
  readonly owner?: "per_player" | "neutral" | "shared" | string;
  readonly count?: number | "unlimited";
  readonly movement?: readonly Movement[];
  readonly properties?: Record<string, readonly (string | number)[] | string | boolean>;
  readonly facing?: string;
  /** The real-world form this component would be manufactured as, named from
   * the catalogue in docs/spec/components.md. Use the millimetres to size and proportion
   * it: a game that declares forms and no appearance still looks like itself
   * rather than like labelled boxes. */
  readonly physical_form?: PhysicalFormName;
  readonly appearance?: Appearance;
  readonly promotion?: Promotion;
  readonly constraints?: readonly string[];
  readonly special?: string;
  readonly types?: Record<string, Record<string, unknown>>;
  readonly one_of_each?: boolean;
  readonly span?: number;
  readonly supply?: number | "unlimited" | "configurable";
  readonly adds?: Record<string, unknown>;
  readonly note?: string;
}

export interface Promotion {
  readonly trigger: string;
  readonly choices: readonly string[];
}

export interface TurnOrder {
  readonly type: "alternating" | "round_robin" | "simultaneous" | "reactive";
  readonly players?: readonly string[];
  readonly actions_per_turn?: number | readonly TurnActionSlot[];
  readonly mandatory?: boolean;
}

export type TurnActionSlot = Record<string, number | string>;

export interface Phase {
  readonly name: string;
  readonly type?: string;
  readonly simultaneous?: boolean;
  readonly server_action?: string | readonly string[];
  readonly action?: string;
  readonly actions_per_turn?: number;
  readonly starts_with?: string;
  readonly trigger?: string;
  readonly choices?: readonly string[];
  readonly ends_when?: string;
  readonly then?: string;
  readonly resolve?: string;
}

export interface Rule {
  readonly definition?: string;
  readonly action?: string;
  readonly constraint?: string;
  readonly constraints?: readonly string[];
  readonly trigger?: string;
  readonly window?: string;
  readonly effect?: string;
  readonly requires?: readonly string[];
  readonly server_resolves?: string;
}

export interface EndCondition {
  readonly result: "win" | "loss" | "draw";
  readonly player?: string;
  readonly condition: string;
  readonly name?: string;
}

export interface Authority {
  readonly server_only: readonly string[];
  readonly client_verifiable: readonly string[];
  readonly wasm_required?: readonly string[];
  /**
   * Argument names in authority entries that refer to nothing declared:
   * which row, which direction, how many players. Declaring them is what
   * lets the engines' reference check have teeth, because a parameter and a
   * typo are otherwise indistinguishable.
   */
  readonly parameters?: readonly string[];
  /**
   * What class of trust each server_only entry needs, keyed by class name.
   *
   * A class says what trust is needed, never who provides it: hidden_state is
   * not "mental poker" and public_randomness is not "commit-reveal". Mapping
   * a class onto a protocol is a transport's job, and a trusted server, an
   * MLS group and a future compiler each read the same declaration
   * differently. Both engines require every server_only entry to appear under
   * exactly one class, and nothing else to appear at all -- an operation that
   * needs no trust does not belong in server_only.
   */
  readonly classes?: Partial<Record<TrustClass, readonly string[]>>;
}

/**
 * The classes of trust a server_only entry may need, and all of them.
 *
 * Closed on purpose: the point of a class is to be arguable, so that a
 * reviewer can say "that is not hidden state, it is a query over it" and be
 * making a checkable claim.
 */
export type TrustClass =
  | "hidden_state"
  | "hidden_state_query"
  | "public_randomness"
  | "secret_aggregate"
  | "race"
  | "standing_value"
  | "secret_audience";

export interface BettingRound {
  readonly actions?: readonly string[];
  readonly ends_when?: string;
}

// ---------------------------------------------------------------------------
// Game State (runtime — flows between client and server)
// ---------------------------------------------------------------------------

export interface GameState {
  readonly game_id: string;
  readonly schema_ref: string;
  readonly sequence: number;
  readonly state_hash?: string;
  readonly status: "setup" | "in_progress" | "finished";
  readonly result?: GameResult;
  readonly turn: string;
  readonly phase: string;
  readonly move_count?: number;
  readonly halfmove_clock?: number;
  readonly zones: Record<string, ZoneState>;
  readonly players: Record<string, PlayerState>;
  readonly counters?: Record<string, number>;
  readonly pending_actions?: readonly PendingAction[];
  readonly pending_commits?: Record<string, string>;
  /** Completed commit-reveal rounds; absent means zero. Bound into every
   * commitment preimage, so a client needs it to commit. See docs/guides/ai-player.md. */
  readonly commit_round?: number;
  readonly simultaneous_actions?: Record<string, unknown>;
  readonly visibility_overrides?: Record<string, Visibility>;
  readonly history_hash?: string;
  readonly timestamp?: string;
}

export type ZoneState =
  | GridState
  | StackState
  | SetState
  | SlotState
  | CounterState
  | TrackState
  | GraphState;

export interface GridState {
  readonly zone_type: "grid";
  readonly cells: Record<string, ComponentInstance | readonly ComponentInstance[] | null>;
  readonly cell_properties?: Record<string, Record<string, unknown>>;
  readonly cell_fog?: Record<string, FogState>;
}

export interface StackState {
  readonly zone_type: "ordered_stack";
  readonly components: readonly ComponentInstance[];
  readonly count?: number;
}

export interface SetState {
  readonly zone_type: "set";
  readonly components: readonly ComponentInstance[];
  readonly count?: number;
}

export interface SlotState {
  readonly zone_type: "single_slot";
  readonly component?: ComponentInstance | null;
}

export interface CounterState {
  readonly zone_type: "counter";
  /**
   * Absent when the viewer may not read this counter.
   *
   * A counter's value is the whole of its contents, so a redacted counter
   * omits it entirely — the same way a redacted set arrives with no
   * components. Render the zone as present but unreadable; do not treat a
   * missing value as zero.
   */
  readonly value?: number;
}

export interface TrackState {
  readonly zone_type: "track";
  readonly positions: Record<string, readonly ComponentInstance[]>;
}

export interface GraphState {
  readonly zone_type: "graph";
  readonly occupants: Record<string, readonly ComponentInstance[]>;
  readonly node_properties?: Record<string, Record<string, unknown>>;
}

export interface ComponentInstance {
  readonly id: string;
  readonly component_type: string;
  readonly owner?: string;
  readonly facing?: "face_up" | "face_down";
  readonly state?: string;
  readonly properties?: Record<string, unknown>;
}

export interface PlayerState {
  readonly user_id?: string;
  readonly seat?: string;
  readonly active?: boolean;
  readonly connected?: boolean;
  readonly score?: number;
  readonly counters?: Record<string, number>;
  readonly zones?: Record<string, ZoneState>;
  readonly clock?: ClockState;
}

export interface ClockState {
  readonly remaining_ms?: number;
  readonly increment_ms?: number;
  readonly running?: boolean;
}

export interface PendingAction {
  readonly player: string;
  readonly action_type: string;
  readonly submitted?: boolean;
}

export interface GameResult {
  readonly outcome: "win" | "draw" | "abandoned";
  readonly winner?: string;
  readonly condition?: string;
  readonly final_scores?: Record<string, number>;
}

// ---------------------------------------------------------------------------
// Move / Action (client <-> server protocol messages)
// ---------------------------------------------------------------------------

export type ActionType =
  | "move_piece"
  | "place"
  | "draw"
  | "play_card"
  | "discard"
  | "roll_dice"
  | "flip"
  | "promote"
  | "swap"
  | "remove"
  | "pass"
  | "resign"
  | "offer_draw"
  | "accept_draw"
  | "decline_draw"
  | "fold"
  | "check"
  | "call"
  | "raise"
  | "all_in"
  | "place_ship"
  | "fire"
  | "castle"
  | "en_passant"
  | "declare_action"
  | "commit"
  | "reveal"
  | "custom";

export type Position =
  | string
  | { readonly zone?: string; readonly cell?: string; readonly index?: number };

export interface Action {
  readonly action_type: ActionType;
  readonly authority?: "client_verifiable" | "server_only";
  readonly component_id?: string;
  readonly component_type?: string;
  readonly from?: Position;
  readonly to?: Position;
  readonly zone?: string;
  readonly count?: number;
  readonly promote_to?: string;
  readonly orientation?: "horizontal" | "vertical";
  readonly rotation?: 0 | 90 | 180 | 270;
  readonly amount?: number;
  readonly side?: "kingside" | "queenside";
  readonly dice_count?: number;
  readonly dice_type?: string;
  readonly swap_with?: string;
  readonly declaration?: string;
  readonly commitment?: string;
  readonly custom_data?: Record<string, unknown>;
}

export type ClientMessageType = "submit_move" | "request_random" | "acknowledge_state";

export interface ClientMessage {
  readonly message_type: ClientMessageType;
  readonly game_id: string;
  readonly player: string;
  readonly sequence?: number;
  readonly action?: Action;
  readonly random_request?: RandomRequest;
  readonly state_hash?: string;
}

export type ServerMessageType =
  | "welcome"
  | "move_confirmed"
  | "move_rejected"
  | "random_result"
  | "randomness_reveal"
  | "reveal"
  | "state_sync";

export interface ServerMessage {
  readonly message_type: ServerMessageType;
  readonly game_id: string;
  readonly sequence?: number;
  readonly action?: Action;
  readonly result_state?: Record<string, unknown>;
  readonly reason?: string;
  readonly random_type?: string;
  readonly random_value?: number | string | readonly unknown[] | Record<string, unknown>;
  readonly reveal_to?: string;
  readonly facts?: readonly Fact[];
  readonly full_state?: GameState;
  readonly token?: string;
  readonly seat?: string;
  readonly server_version?: string;
  readonly protocol_version?: number;
  /**
   * Commitment to the room's randomness seed: hex SHA-256. Carried by
   * `welcome` before any player acts, repeated on every `random_result`, and
   * named again by `randomness_reveal`. See `verifyRoll` in `randomness.ts`.
   */
  readonly commitment?: string;
  /** As `commitment`, under the name the welcome message uses. */
  readonly randomness_commitment?: string;
  /** Which draw of the room's randomness a `random_result` was. */
  readonly draw?: number;
  /**
   * How many faces each die of a roll had. The result is broadcast but the
   * request is not, so this is what lets an observer check a roll it did not
   * ask for.
   */
  readonly faces?: number;
  /** The revealed seed, hex of 32 bytes. Only on `randomness_reveal`. */
  readonly seed?: string;
  /** How many draws the room made. Only on `randomness_reveal`. */
  readonly draws?: number;
}

export interface RandomRequest {
  readonly random_type: "roll" | "draw" | "shuffle";
  readonly dice_type?: string;
  readonly dice_count?: number;
  readonly draw_from?: string;
  readonly draw_count?: number;
  readonly shuffle_zone?: string;
}

export interface Fact {
  readonly fact_type: string;
  readonly component_id?: string;
  readonly zone?: string;
  readonly position?: Position;
  readonly properties?: Record<string, unknown>;
  readonly previous_visibility?: "hidden" | "private";
  readonly new_visibility?: "public" | "private";
}

// ---------------------------------------------------------------------------
// Event Log (hash-chained JSONL for tournament integrity)
// ---------------------------------------------------------------------------

export type EventType =
  | "move_applied"
  | "state_transition"
  | "game_over"
  | "random_value"
  | "visibility_change";

export interface GameEvent {
  readonly game_id: string;
  readonly sequence: number;
  readonly event_type: EventType;
  readonly player: string;
  readonly state_hash: string;
  readonly prev_hash: string;
  readonly event_hash: string;
  readonly payload: EventPayload;
}

export interface EventPayload {
  readonly action?: string;
  readonly component_id?: string;
  readonly from?: string;
  readonly to?: string;
  readonly captured?: string;
  readonly detail?: string;
  readonly transition?: string;
  readonly next_player?: string;
  readonly outcome?: "win" | "draw" | "abandoned";
  readonly winner?: string;
  readonly condition?: string;
  readonly random_type?: string;
  readonly random_result?: unknown;
  readonly zone?: string;
  readonly visibility?: string;
  readonly revealed_to?: string;
  readonly final_scores?: Record<string, number>;
}

// ---------------------------------------------------------------------------
// Component Registry (reusable component definitions)
// ---------------------------------------------------------------------------

export type ComponentType =
  | "stone"
  | "disc"
  | "pawn"
  | "token"
  | "die"
  | "card_deck"
  | "tile"
  | "piece_set"
  | "counter"
  | "card"
  | "tile_set";

export interface RegistryEntry {
  readonly id: string;
  readonly component_type: ComponentType;
  readonly name?: string;
  readonly extends?: string;
  readonly subset_of?: string;
  readonly shape?: string;
  readonly available_colors?: readonly string[];
  readonly supply?: number | "unlimited" | "configurable";
  readonly count?: number;
  readonly total?: number;
  readonly facing?: string;
  readonly flip?: boolean;
  readonly variants?: Record<string, Variant> | readonly Variant[];
  readonly properties?: readonly string[];
  readonly sides?: Record<string, unknown>;
  readonly suits?: readonly string[];
  readonly suit_symbols?: readonly string[];
  readonly suit_colors?: Record<string, string>;
  readonly ranks?: readonly (string | number)[];
  readonly rank_values?: Record<string, number | readonly number[]>;
  readonly faces?: number;
  readonly values?: readonly (string | number)[];
  readonly pieces?: Record<string, PieceDefinition>;
  readonly movement?: Record<string, string>;
  readonly distribution?: Record<string, TileDistribution>;
  readonly physical?: PhysicalForm;
  readonly visibility?: Visibility;
  readonly glyphs?: Record<string, Record<string, string>>;
  readonly note?: string;
}

export interface Variant {
  readonly shape?: string;
  readonly fill?: string;
  readonly stroke?: string;
  readonly glyph?: string;
  readonly glyph_color?: string;
  readonly label?: string;
  readonly size?: string;
  readonly color?: string;
  readonly pattern?: string;
}

export interface PieceDefinition {
  readonly glyph?: string;
  readonly promoted?: string;
  readonly count?: number;
  readonly movement?: string;
}

export interface TileDistribution {
  readonly count: number;
  readonly points: number;
}

export interface PhysicalForm {
  readonly size_mm?: readonly number[];
  readonly thickness_mm?: number;
  readonly material?: string;
  readonly weight_g?: number;
}

// ---------------------------------------------------------------------------
// Effects (used by library entries)
// ---------------------------------------------------------------------------

export type Effect =
  | { readonly sequence: readonly Effect[] }
  | { readonly if: string; readonly then: Effect; readonly else?: Effect }
  | { readonly for_each: ForEachSpec; readonly do: Effect }
  | { readonly repeat: number; readonly body: Effect }
  | { readonly remove: TargetSpec }
  | { readonly flip: TargetSpec }
  | { readonly promote: PromoteSpec }
  | { readonly add_counter: CounterSpec }
  | { readonly set_counter: CounterSpec }
  | { readonly invoke: string }
  | { readonly set_cell_property: CellPropertySpec };

export interface ForEachSpec {
  readonly collection: string;
  readonly variable: string;
}

export interface TargetSpec {
  readonly zone?: string;
  readonly position?: string;
  readonly condition?: string;
}

export interface PromoteSpec {
  readonly target: TargetSpec;
  readonly to: string;
}

export interface CounterSpec {
  readonly counter: string;
  readonly value: number | string;
  readonly player?: string;
}

export interface CellPropertySpec {
  readonly zone: string;
  readonly position: string;
  readonly property: string;
  readonly value: unknown;
}
