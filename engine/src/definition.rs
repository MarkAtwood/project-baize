use indexmap::IndexMap;
use serde::{Deserialize, Serialize};

/// Top-level game definition. This is the "document" a game designer authors.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GameDefinition {
    pub game: GameMetadata,
    pub zones: IndexMap<String, Zone>,
    pub components: IndexMap<String, Component>,
    pub turn_order: TurnOrder,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub phases: Vec<Phase>,
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub library: IndexMap<String, LibraryEntry>,
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub rules: IndexMap<String, Rule>,
    pub end_conditions: Vec<EndCondition>,
    pub authority: Authority,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub wasm_module: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub hand_rankings: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub betting_round: Option<BettingRound>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub partnerships: Vec<Vec<String>>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub visibility_transitions: Vec<VisibilityTransitionRule>,
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub triggers: IndexMap<String, TriggerDef>,
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub resources: IndexMap<String, ResourceDef>,
    /// Audiences that are not seats: see [`Group`].
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub groups: IndexMap<String, Group>,
    /// How to show the game: see [`Presentation`].
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub presentation: Option<Presentation>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GameMetadata {
    pub name: String,
    pub players: Players,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub information: Option<InformationType>,
    /// Prose about the game as a whole: what the definition simplifies, and
    /// what it cannot yet say. Zones, components, phases, rules and end
    /// conditions have carried one all along; `game` did not.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
    /// Keys the schema permits here but this struct does not model.
    ///
    /// `game` is as permissive as zone, component, phase, rule and
    /// end_condition, and was as lossy. An attribution notice -- naming the
    /// designer, the publisher and where to find the real thing -- is a
    /// courtesy rather than an obligation, and this is where one survives
    /// without being typed first.
    #[serde(flatten)]
    pub extra: IndexMap<String, serde_json::Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Players {
    Named(Vec<String>),
    Range { min: u32, max: u32 },
}

/// How a group's membership is fixed.
///
/// Both values describe an audience that [`crate::visibility`] cannot
/// compute, for two different reasons, and the distinction is what tells a
/// transport which construction has to deliver the zone.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum GroupMembership {
    /// Membership is fixed by hidden state, and is itself a secret.
    ///
    /// Who the spies are is the thing `spy_roster` exists to hide, so
    /// deciding whether a viewer may read it requires first knowing the
    /// answer it protects. No function over public structure can resolve
    /// this, in this language or any other.
    Secret,
    /// Membership follows whoever currently holds a component.
    ///
    /// Mafia de Cuba's box is readable by the player holding it and by
    /// nobody else, so the audience changes hands as the box does. This is
    /// computable from public state, unlike `Secret`, but not by a
    /// redaction function: that function is deliberately given no access to
    /// game logic.
    Holder,
}

/// A named audience whose membership the engine cannot resolve.
///
/// A zone private to a group is served to nobody, which is the safe reading
/// and not a useful one: the point of declaring the group is to say that the
/// audience is real and to name the state that fixes it, so that a transport
/// with the right construction can deliver what this engine cannot. Without
/// this declaration a group name and a misspelling of `owner` were the same
/// thing, and both silently hid a zone from everybody.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Group {
    pub membership: GroupMembership,
    /// The zone whose contents fix who belongs to this group.
    pub determined_by: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

// --- Presentation ---

/// How to show the game.
///
/// Every field is advice about appearance. None of it is rule state, and none
/// of it may decide what a player is allowed to see: that is the zone's
/// visibility, enforced by [`crate::visibility::filter_for_viewer`] before a
/// client is handed anything. A client renders from the state it was served,
/// which for a hidden zone is a count and nothing else, so a presentation
/// block cannot leak what the filter removed -- there is nothing left in hand
/// to leak. Treat that as the invariant it is: a renderer that needs state
/// the viewer was not served is asking the wrong question.
///
/// The whole block is optional, and so is every field in it. A definition
/// without one still plays, and a client that ignores one still renders
/// correctly -- less prettily. That is deliberate: presentation must never
/// become a second place where a game is partly defined.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Presentation {
    /// The visual family, naming a preset a client ships rather than art this
    /// definition carries.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub style: Option<Style>,
    /// Where each zone sits, keyed by zone name.
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub table: IndexMap<String, ZoneLayout>,
    /// How components look, keyed by component name.
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub appearance: IndexMap<String, Appearance>,
    /// How moves are entered.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub interaction: Option<Interaction>,
}

/// The visual family a game belongs to.
///
/// Most board games fall into a few families, so a game names one instead of
/// describing itself. [`Style::Plain`] is the default and always available:
/// shapes, colours and glyphs, with no themed assets to ship or miss.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Style {
    Plain,
    Chess,
    Go,
    Cards,
    Hex,
    Mancala,
    Track,
    Tiles,
}

/// Where one zone sits on the table, and how its contents sit inside it.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ZoneLayout {
    /// `[x, y, width, height]` in table units: an arbitrary grid the client
    /// scales to the viewport, fixing relative placement and proportion and
    /// never pixels. `x` and `y` are the top-left corner.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub at: Option<Vec<f64>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub arrange: Option<Arrange>,
    /// Whose instance of a per-player zone this describes, from the viewer's
    /// seat: `self`, `opponents`, or a declared player or group.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub seat: Option<String>,
    /// A board image this zone is drawn on, as a path a client resolves
    /// against the game's asset directory. The engine never loads it.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub image: Option<String>,
    /// Explicit `[x, y]` for named sites, for geometry no tiling generates.
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub sites: IndexMap<String, Vec<f64>>,
    /// Draw order among overlapping zones, higher in front.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub z: Option<i32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub label: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

/// How a zone's contents are laid out within its box.
///
/// [`Arrange::Sites`] places components at the coordinates the zone's own
/// geometry already defines -- its dimensions, nodes, points or lanes -- and
/// is the right choice for any board. The rest are for containers with no
/// geometry of their own.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Arrange {
    /// At the coordinates the zone's geometry defines.
    Sites,
    /// A held hand, overlapping and angled.
    Fan,
    Row,
    Column,
    /// A stack showing only its top.
    Pile,
    /// An overlapping row where every component stays partly visible.
    Spread,
    Grid,
}

/// What one component looks like: the glyph primitive.
///
/// Every piece in every game reduces to a shape bearing a mark. A Go stone is
/// a circle with no glyph, a chess king a circle bearing U+2654, a Scrabble
/// tile a square bearing a letter and a small value. A component with no
/// appearance is drawn from its `physical_form` and `component_type`, which is
/// why an undecorated game still looks like a game.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Appearance {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub shape: Option<Shape>,
    /// Body colour: a CSS colour, or `owner` to take the owning player's seat
    /// colour, which is how one declaration serves every player's pieces.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fill: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stroke: Option<String>,
    /// A mark borne on the component: a character, which may be any Unicode
    /// symbol, or a named symbol a client ships. Text is drawn, not loaded,
    /// so a glyph costs no asset.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub glyph: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub glyph_color: Option<String>,
    /// Secondary text, smaller than the glyph, for a point value or a cost.
    /// A reference in braces such as `{points}` is substituted from the
    /// component's properties.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub label: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub scale: Option<f64>,
    /// An image for this component. The engine never loads it, and a client
    /// that cannot resolve one falls back to the primitive.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub asset: Option<String>,
    /// Appearance per facing, each overriding the fields it names. This is how
    /// one card declaration carries both a face and the back it shares with
    /// every other card.
    ///
    /// Facing is display and rule state only and decides nothing about
    /// visibility. A face-down component in a public zone is visible to
    /// everyone, so a client must draw the back without relying on it to keep
    /// a secret: what is secret is in a hidden or private zone, and the filter
    /// already removed it.
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub faces: IndexMap<String, Appearance>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

/// The silhouette of a component.
///
/// [`Shape::Custom`] defers to `asset`, and without one a client falls back to
/// the component type's default.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Shape {
    Circle,
    Square,
    RoundedRect,
    Hexagon,
    Meeple,
    Disc,
    Cube,
    Cylinder,
    Standee,
    Custom,
}

/// A manufacturing form factor from the catalogue in `docs/spec/components.md`.
///
/// Naming one gives a client real-world dimensions to size and proportion a
/// component by, which is the cheapest way to make a game look like itself:
/// a 63x88mm card drawn at that proportion reads as a card with no art at
/// all. It also gives print-and-play and manufacturing export their specs.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PhysicalForm {
    PokerCard,
    BridgeCard,
    TarotCard,
    MiniCard,
    SquareTile,
    HexTile,
    LargeTile,
    Meeple,
    DiscSmall,
    DiscLarge,
    #[serde(rename = "cube_8mm")]
    Cube8mm,
    #[serde(rename = "cube_10mm")]
    Cube10mm,
    PawnCone,
    StandeeSmall,
    StandeeLarge,
    D4Standard,
    D6Standard,
    D6Large,
    D8Standard,
    D10Standard,
    D12Standard,
    D20Standard,
    TokenRound,
    CoinMetal,
}

/// How moves are entered.
///
/// Legality is not interaction: the engine says which moves are allowed, and
/// this says what the player does with their hands to express one.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Interaction {
    /// The gesture a zone affords, keyed by zone name.
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub gestures: IndexMap<String, Gesture>,
    /// For an action no single gesture expresses, the picks that build it,
    /// keyed by action name. Building a settlement and paying for it is one
    /// action and several picks. A client walks these in order, holding its
    /// own state as it goes, and submits the action once.
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub sequences: IndexMap<String, Vec<InputStep>>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Gesture {
    Tap,
    Drag,
    DragOrTap,
    /// Shown but never touched, such as a score track.
    None,
}

/// One pick in a multi-step action: what the player chooses, and where from.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct InputStep {
    pub pick: Pick,
    /// The zone a component is picked from. Required when `pick` is
    /// [`Pick::Component`].
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub from: Option<String>,
    /// The zone a site is picked in. Required when `pick` is [`Pick::Site`].
    #[serde(default, rename = "in", skip_serializing_if = "Option::is_none")]
    pub in_zone: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub options: Vec<String>,
    /// `[minimum, maximum]` when `pick` is [`Pick::Number`].
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub range: Option<Vec<i64>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub optional: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub prompt: Option<String>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Pick {
    Component,
    Site,
    Zone,
    Player,
    Number,
    Option,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum InformationType {
    Perfect,
    Imperfect,
}

// --- Visibility ---

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Visibility {
    Tier(VisibilityTier),
    Private { private: String },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum VisibilityTier {
    Public,
    Hidden,
}

// --- Zones ---

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Zone {
    pub zone_type: ZoneType,
    pub visibility: Visibility,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub per_player: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub capacity: Option<Capacity>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dimensions: Option<Dimensions>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub intersections: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub labels: Option<GridLabels>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub coloring: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub adjacency: Option<Adjacency>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub valid_cells: Option<Vec<[u32; 2]>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub star_points: Option<Vec<[u32; 2]>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub draw_visibility: Option<Visibility>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dynamic: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub length: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub lanes: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub points: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub connectivity: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub edge_ownership: Option<serde_json::Value>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub cell_type: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub direction: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub nodes: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub edges: Option<Vec<[String; 2]>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub node_properties: Option<IndexMap<String, IndexMap<String, serde_json::Value>>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub cell_properties: Option<IndexMap<String, IndexMap<String, serde_json::Value>>>,
    /// Maximum components per cell: 1 = no stacking (default), 0 = unlimited.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stacking_limit: Option<u32>,
    /// Storage backend hint: "dense" or "sparse". Auto-selected if omitted.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub storage: Option<String>,
    /// Fog of war configuration for per-cell per-player visibility.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fog_of_war: Option<FogOfWarConfig>,
    /// Keys the schema permits but this struct does not model.
    ///
    /// The schema leaves `additionalProperties` open on this definition,
    /// games have used that permission, and both engines used to discard
    /// whatever they found there: Ogre's component stats, Snakes and
    /// Ladders' actual snakes and ladders, and `note` on most rules were
    /// all parsed and thrown away. Capturing them keeps a definition that
    /// goes through an engine the same definition that came in.
    #[serde(flatten)]
    pub extra: IndexMap<String, serde_json::Value>,
}

/// Configuration for fog of war on a grid zone.
///
/// When present, each cell has per-player visibility state:
/// - **Unexplored**: player has never seen this cell
/// - **Visible**: player has a unit within vision_range
/// - **Fogged**: previously seen but no longer in range
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FogOfWarConfig {
    /// Manhattan distance for unit vision. 0 = no automatic fog updates (manual only).
    #[serde(default)]
    pub vision_range: u32,
    /// Initial fog state for all cells: "unexplored", "visible", or "fogged".
    #[serde(default = "default_fog_state")]
    pub default_state: String,
    /// Whether terrain (cell_properties) remains visible in fogged cells.
    #[serde(default = "default_true")]
    pub remember_terrain: bool,
}

fn default_fog_state() -> String {
    "unexplored".to_string()
}

fn default_true() -> bool {
    true
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ZoneType {
    Grid,
    HexGrid,
    Graph,
    OrderedStack,
    Set,
    Queue,
    SingleSlot,
    Track,
    Counter,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Capacity {
    Limit(u32),
    Unlimited(UnlimitedTag),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct UnlimitedTag;

impl Serialize for UnlimitedTag {
    fn serialize<S: serde::Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str("unlimited")
    }
}

impl<'de> Deserialize<'de> for UnlimitedTag {
    fn deserialize<D: serde::Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let s = String::deserialize(deserializer)?;
        if s == "unlimited" {
            Ok(UnlimitedTag)
        } else {
            Err(serde::de::Error::custom(format!(
                "expected \"unlimited\", got \"{s}\""
            )))
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Dimensions {
    Grid([u32; 2]),
    Single(u32),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GridLabels {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub files: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ranks: Option<Vec<serde_json::Value>>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Adjacency {
    #[serde(rename = "orthogonal_4")]
    Orthogonal4,
    #[serde(rename = "orthogonal_8")]
    Orthogonal8,
    #[serde(rename = "hex_6")]
    Hex6,
}

// --- Components ---

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Component {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub registry: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub extends: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub owner: Option<Owner>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub count: Option<ComponentCount>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub movement: Vec<MovementPrimitive>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub properties: Option<IndexMap<String, serde_json::Value>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub facing: Option<String>,
    /// The real-world form this component would be manufactured as, named
    /// from the catalogue in `docs/spec/components.md`.
    ///
    /// Optional, and it changes no rule. A client uses the millimetres to
    /// size and proportion the component, which is what lets a game that
    /// declares forms and no appearance still look like itself rather than
    /// like labelled boxes; print-and-play export uses them as dimensions.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub physical_form: Option<PhysicalForm>,
    /// What this component looks like: see [`Appearance`].
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub appearance: Option<Appearance>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub promotion: Option<Promotion>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub constraints: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub special: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub types: Option<IndexMap<String, serde_json::Value>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub one_of_each: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub span: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub supply: Option<serde_json::Value>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub adds: Option<serde_json::Value>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
    /// Keys the schema permits but this struct does not model.
    ///
    /// The schema leaves `additionalProperties` open on this definition,
    /// games have used that permission, and both engines used to discard
    /// whatever they found there: Ogre's component stats, Snakes and
    /// Ladders' actual snakes and ladders, and `note` on most rules were
    /// all parsed and thrown away. Capturing them keeps a definition that
    /// goes through an engine the same definition that came in.
    #[serde(flatten)]
    pub extra: IndexMap<String, serde_json::Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Owner {
    PerPlayer(PerPlayerTag),
    Named(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PerPlayerTag;

impl Serialize for PerPlayerTag {
    fn serialize<S: serde::Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str("per_player")
    }
}

impl<'de> Deserialize<'de> for PerPlayerTag {
    fn deserialize<D: serde::Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let s = String::deserialize(deserializer)?;
        if s == "per_player" {
            Ok(PerPlayerTag)
        } else {
            Err(serde::de::Error::custom(format!(
                "expected \"per_player\", got \"{s}\""
            )))
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum ComponentCount {
    Finite(u32),
    Unlimited(UnlimitedTag),
}

// --- Movement ---

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovementPrimitive {
    pub primitive: PrimitiveType,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub direction: Option<Direction>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub distance: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dx: Option<i32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dy: Option<i32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub target_zone: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub condition: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub repeat: Option<serde_json::Value>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub after: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub side: Option<CastleSide>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub over: Option<u32>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PrimitiveType {
    Step,
    Slide,
    Hop,
    Leap,
    Place,
    Draw,
    MoveTo,
    Swap,
    Remove,
    Promote,
    Flip,
    Castle,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum Direction {
    Single(DirectionName),
    Multiple(Vec<DirectionName>),
    Custom(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DirectionName {
    Orthogonal,
    Diagonal,
    Adjacent,
    Forward,
    ForwardDiagonal,
    Backward,
    BackwardDiagonal,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CastleSide {
    Kingside,
    Queenside,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Promotion {
    pub trigger: String,
    pub choices: Vec<String>,
}

// --- Turn structure ---

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TurnOrder {
    #[serde(rename = "type")]
    pub turn_type: TurnOrderType,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub players: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub actions_per_turn: Option<ActionsPerTurn>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mandatory: Option<bool>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TurnOrderType {
    Alternating,
    RoundRobin,
    Simultaneous,
    Reactive,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum ActionsPerTurn {
    Count(u32),
    Structured(Vec<IndexMap<String, serde_json::Value>>),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Phase {
    pub name: String,
    #[serde(default, rename = "type", skip_serializing_if = "Option::is_none")]
    pub phase_type: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub simultaneous: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub server_action: Option<ServerAction>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub action: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub actions_per_turn: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub starts_with: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub trigger: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub choices: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ends_when: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub then: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub resolve: Option<String>,
    /// Why this phase exists, in prose.
    ///
    /// Root leans on these: fifteen phases across four asymmetric
    /// factions, where the note is often the only thing distinguishing
    /// one faction's turn from another's. Both engines parsed the key and
    /// dropped it, so a definition that round-tripped through either came
    /// back unreadable, and the round-trip test passed because both sides
    /// dropped it identically.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
    /// Keys the schema permits but this struct does not model.
    ///
    /// The schema leaves `additionalProperties` open on this definition,
    /// games have used that permission, and both engines used to discard
    /// whatever they found there: Ogre's component stats, Snakes and
    /// Ladders' actual snakes and ladders, and `note` on most rules were
    /// all parsed and thrown away. Capturing them keeps a definition that
    /// goes through an engine the same definition that came in.
    #[serde(flatten)]
    pub extra: IndexMap<String, serde_json::Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum ServerAction {
    Single(String),
    Multiple(Vec<String>),
}

// --- Rules ---

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Rule {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub definition: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub action: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub constraint: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub constraints: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub trigger: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub window: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub effect: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub requires: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub server_resolves: Option<String>,
    /// Why this rule exists, or what the rulebook says, in prose.
    ///
    /// Used by many games and dropped by both engines until now, which is
    /// how the gap was found: a test that no field with data is lost in
    /// one round trip, rather than that two round trips agree.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
    /// Keys the schema permits but this struct does not model.
    ///
    /// The schema leaves `additionalProperties` open on this definition,
    /// games have used that permission, and both engines used to discard
    /// whatever they found there: Ogre's component stats, Snakes and
    /// Ladders' actual snakes and ladders, and `note` on most rules were
    /// all parsed and thrown away. Capturing them keeps a definition that
    /// goes through an engine the same definition that came in.
    #[serde(flatten)]
    pub extra: IndexMap<String, serde_json::Value>,
}

// --- Triggers ---

/// A trigger that fires after a specific action type, opening a claim window.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TriggerDef {
    /// Action type string that activates this trigger (e.g. "discard").
    pub on_action: String,
    /// Optional CEL condition that must be true for the trigger to fire.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub condition: Option<String>,
    /// Claim window configuration.
    pub claim_window: ClaimWindowDef,
}

/// Configuration for a claim window opened by a trigger.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ClaimWindowDef {
    /// Who may submit claims: "all_except_current" or "next_in_order".
    pub eligible: String,
    /// Claim action names eligible players may submit.
    pub actions: Vec<String>,
    /// Priority order for resolving competing claims (highest first).
    pub priority: Vec<String>,
    /// Seconds before server auto-submits default for non-respondents.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub timeout: Option<u32>,
    /// Action auto-submitted for non-respondents (typically "pass").
    pub default: String,
}

// --- Resources ---

/// An external data resource referenced by game logic.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ResourceDef {
    /// Resource type: "word_list", "lookup_table".
    #[serde(rename = "type")]
    pub resource_type: String,
    /// Identifier for the specific resource (e.g. "twl06", "sowpods").
    pub name: String,
    /// Human-readable note.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

// --- Library entries ---

/// A named library entry: either a CEL expression (string) or a perturber effect (object).
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum LibraryEntry {
    Expression(String),
    Effect(crate::perturber::Effect),
}

// --- End conditions ---

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EndCondition {
    pub result: EndResult,
    pub condition: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub player: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub name: Option<String>,
    /// Why this condition exists, in prose. Dropped by both engines
    /// until now, like [`Phase::note`]; no game uses it yet.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
    /// Keys the schema permits but this struct does not model.
    ///
    /// The schema leaves `additionalProperties` open on this definition,
    /// games have used that permission, and both engines used to discard
    /// whatever they found there: Ogre's component stats, Snakes and
    /// Ladders' actual snakes and ladders, and `note` on most rules were
    /// all parsed and thrown away. Capturing them keeps a definition that
    /// goes through an engine the same definition that came in.
    #[serde(flatten)]
    pub extra: IndexMap<String, serde_json::Value>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EndResult {
    Win,
    Loss,
    Draw,
}

// --- Authority ---

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Authority {
    pub server_only: Vec<String>,
    pub client_verifiable: Vec<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub wasm_required: Vec<String>,
    /// Argument names that refer to nothing declared: which row, which
    /// direction, how many players.
    ///
    /// Declaring them is what gives [`Authority::check_references`] its
    /// teeth. Without the list every unresolved argument would have to be
    /// tolerated, because a parameter and a typo look alike; with it, a name
    /// that is neither resolvable nor declared is a mistake.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub parameters: Vec<String>,
    /// What class of trust each [`Authority::server_only`] entry needs.
    ///
    /// Keyed by class name, which must be one of [`TRUST_CLASSES`]. A class
    /// says what trust is needed, never who provides it: `hidden_state` is
    /// not "mental poker" and `public_randomness` is not "commit-reveal".
    /// Mapping a class onto a protocol is a transport's job, and a trusted
    /// server, an MLS group and a future compiler each read the same
    /// declaration differently.
    ///
    /// Empty is tolerated by serde so that a definition built in memory need
    /// not fill it, but [`Authority::check_classes`] requires every
    /// `server_only` entry to be classified, so a definition with any
    /// `server_only` entry and no classes does not validate.
    #[serde(default, skip_serializing_if = "std::collections::BTreeMap::is_empty")]
    pub classes: std::collections::BTreeMap<String, Vec<String>>,
}

/// The classes of trust a `server_only` entry may need, and all of them.
///
/// Closed on purpose. The point of a class is to be arguable: a reviewer
/// should be able to say "that is not hidden state, it is a query over it"
/// and be making a checkable claim, which an open vocabulary cannot support.
/// Counts across the catalogue, and the reasoning for each, are in the issue
/// tracker under baize-zi2m.
pub const TRUST_CLASSES: [&str; 7] = [
    "hidden_state",
    "hidden_state_query",
    "public_randomness",
    "secret_aggregate",
    "race",
    "standing_value",
    "secret_audience",
];

impl Authority {
    /// Every entry across all three lists.
    pub fn entries(&self) -> impl Iterator<Item = &str> {
        self.server_only
            .iter()
            .chain(&self.client_verifiable)
            .chain(&self.wasm_required)
            .map(String::as_str)
    }

    /// Split one entry into its verb and its argument atoms.
    ///
    /// An entry is either an operation -- a verb and parenthesised arguments,
    /// as `deal(draw_deck, hand, 2)` -- or a bare capability naming an aspect
    /// of the game whose verifiability is claimed, as `battle_resolution`. A
    /// capability yields no atoms.
    ///
    /// Three argument idioms are flattened to the atoms they contain: a named
    /// argument `count:1` yields its value, a flow `bar -> board` yields both
    /// ends, and a path `board/cell` is left whole for the caller to resolve
    /// by its head.
    ///
    /// Returns `None` if the entry does not parse. The schema enforces the
    /// same grammar as a pattern, so a definition that validated cannot get
    /// here with an unparseable entry; this reports it rather than panicking
    /// for callers that build a definition in memory.
    pub fn parse_entry(entry: &str) -> Option<(&str, Vec<&str>)> {
        let e = entry.trim();
        let Some(open) = e.find('(') else {
            return (!e.is_empty()).then_some((e, Vec::new()));
        };
        let close = e.rfind(')')?;
        if close < open {
            return None;
        }
        let verb = e[..open].trim();
        let mut atoms = Vec::new();
        for arg in e[open + 1..close].split(',') {
            let arg = arg.trim();
            if arg.is_empty() {
                continue;
            }
            // A named argument contributes its value, not its label: the
            // label is part of the verb's shape rather than a reference.
            let arg = match arg.split_once(':') {
                Some((_, value)) => value.trim(),
                None => arg,
            };
            for part in arg.split("->") {
                let part = part.trim();
                if !part.is_empty() {
                    atoms.push(part);
                }
            }
        }
        Some((verb, atoms))
    }

    /// Whether an atom is a literal rather than a reference: `2`, or `2d6`.
    pub fn is_literal(atom: &str) -> bool {
        if !atom.is_empty() && atom.bytes().all(|b| b.is_ascii_digit()) {
            return true;
        }
        match atom.split_once('d') {
            Some((n, sides)) => {
                !n.is_empty()
                    && !sides.is_empty()
                    && n.bytes().all(|b| b.is_ascii_digit())
                    && sides.bytes().all(|b| b.is_ascii_digit())
            }
            None => false,
        }
    }

    /// Check that every argument names something.
    ///
    /// `known` holds the declared zones, components and players. An argument
    /// passes if it is a literal, if it resolves against `known` -- by its
    /// head, so `board/cell` needs only `board` -- or if it is declared in
    /// [`Authority::parameters`]. Anything else is a reference to nothing,
    /// which is what this exists to catch: `games/root.json` once listed
    /// `roll(battle_dice)` with no such component anywhere, and the test
    /// covering it asserted only that some entry contained "roll".
    pub fn check_references(
        &self,
        known: &std::collections::HashSet<&str>,
    ) -> crate::error::Result<()> {
        use crate::error::BaizeError;

        for entry in self.entries() {
            let Some((verb, atoms)) = Self::parse_entry(entry) else {
                return Err(BaizeError::Validation(format!(
                    "authority entry {entry:?} does not parse as a verb with arguments or a bare capability"
                )));
            };
            if verb.is_empty() {
                return Err(BaizeError::Validation(format!(
                    "authority entry {entry:?} has no verb"
                )));
            }
            for atom in atoms {
                if Self::is_literal(atom) {
                    continue;
                }
                let head = atom.split('/').next().unwrap_or(atom);
                if known.contains(head) || self.parameters.iter().any(|p| p == head) {
                    continue;
                }
                return Err(BaizeError::Validation(format!(
                    "authority entry {entry:?} names {head:?}, which is not a declared \
                     zone, component or player, and is not listed in authority.parameters"
                )));
            }
        }
        Ok(())
    }

    /// Check that every `server_only` entry is classified, and only those.
    ///
    /// Four things, in the order a mistake is most likely to be made:
    ///
    /// 1. Every class name is one of [`TRUST_CLASSES`].
    /// 2. Every entry listed under a class is a `server_only` entry. An entry
    ///    that needs no trust does not belong in `server_only`, so it cannot
    ///    be given a class either; this is what catches the attempt.
    /// 3. No entry appears under two classes.
    /// 4. Every `server_only` entry appears under one. This is the check the
    ///    classes exist for: it is what makes an unclassified operation an
    ///    error rather than a comment nobody reads.
    ///
    /// Note what is *not* checked: that no zone belongs to two runs. A run is
    /// derived by [`Authority::runs`], which partitions, so a zone is in
    /// exactly one run by construction and the check could not fail. The
    /// issue that specified it (baize-6w6y) asked for it as a guard against a
    /// declared membership that disagreed with the entries; deriving the
    /// membership instead of declaring it is what removed the possibility.
    pub fn check_classes(&self) -> crate::error::Result<()> {
        use crate::error::BaizeError;
        use std::collections::HashMap;

        let mut owner: HashMap<&str, &str> = HashMap::new();
        for (class, entries) in &self.classes {
            if !TRUST_CLASSES.contains(&class.as_str()) {
                return Err(BaizeError::Validation(format!(
                    "authority.classes names class {class:?}, which is not one of \
                     {TRUST_CLASSES:?}"
                )));
            }
            for entry in entries {
                if !self.server_only.iter().any(|e| e == entry) {
                    return Err(BaizeError::Validation(format!(
                        "authority.classes puts {entry:?} under {class:?}, but it is not \
                         in authority.server_only; only an operation that needs trust has \
                         a class of it"
                    )));
                }
                if let Some(first) = owner.insert(entry, class) {
                    return Err(BaizeError::Validation(format!(
                        "authority entry {entry:?} is under two classes, {first:?} and \
                         {class:?}; one operation needs one class of trust"
                    )));
                }
            }
        }
        for entry in &self.server_only {
            if !owner.contains_key(entry.as_str()) {
                return Err(BaizeError::Validation(format!(
                    "authority.server_only holds {entry:?} with no class in \
                     authority.classes; say which of {TRUST_CLASSES:?} it needs, or take \
                     it out of server_only if it needs no trust at all"
                )));
            }
        }
        Ok(())
    }

    /// The runs of hidden state this game opens, as sets of zone and
    /// component names.
    ///
    /// A run is *not* a zone. It is the transitive closure of the names that
    /// `hidden_state` operations move positions between, because a transport
    /// must open one run over all of them or none: mahjong's `wall` and
    /// `dead_wall` look like two decks and are one, since
    /// `reserve(wall, dead_wall, count:14)` takes positions from the first
    /// into the second, and anything that opened them separately could not
    /// carry that operation. Grouping by an operation's first argument gets
    /// that case wrong, and `skip-bo`'s `draw_pile` and `stockpile` with it.
    ///
    /// Nothing declares this, which is the point: the membership follows from
    /// entries that are already reference-checked, so there is no second
    /// place for it to disagree with itself. Across the catalogue it comes
    /// out as 39 games with no run, 35 with one, 3 with two and 2 with three,
    /// the largest being `fury-of-dracula` -- two decks and a hidden position
    /// that never exchange a position with each other -- and `root`.
    ///
    /// `known` holds the declared zones, components and players, so that a
    /// parameter such as `count` is not mistaken for a zone. Returns the runs
    /// in no particular order, each sorted.
    pub fn runs(&self, known: &std::collections::HashSet<&str>) -> Vec<Vec<String>> {
        use std::collections::BTreeMap;

        // Union-find, flat: a run spans a handful of zones, so the parent map
        // is a BTreeMap and find walks it. ponytail: O(n) per find with no
        // rank or path compression, which is nothing at this size; if a game
        // ever declares hundreds of linked zones, add compression.
        let mut parent: BTreeMap<&str, &str> = BTreeMap::new();
        fn find<'a>(parent: &BTreeMap<&'a str, &'a str>, mut x: &'a str) -> &'a str {
            while let Some(&p) = parent.get(x) {
                if p == x {
                    break;
                }
                x = p;
            }
            x
        }

        let empty = Vec::new();
        let hidden = self.classes.get("hidden_state").unwrap_or(&empty);
        let mut named: Vec<Vec<&str>> = Vec::new();
        for entry in hidden {
            let Some((_, atoms)) = Self::parse_entry(entry) else {
                continue;
            };
            let refs: Vec<&str> = atoms
                .into_iter()
                .map(|a| a.split('/').next().unwrap_or(a))
                .filter(|a| known.contains(a))
                .collect();
            for r in &refs {
                parent.entry(r).or_insert(r);
            }
            named.push(refs);
        }
        for refs in &named {
            for pair in refs.windows(2) {
                let (a, b) = (find(&parent, pair[0]), find(&parent, pair[1]));
                if a != b {
                    parent.insert(a, b);
                }
            }
        }

        let mut runs: BTreeMap<&str, Vec<String>> = BTreeMap::new();
        for name in parent.keys() {
            runs.entry(find(&parent, name))
                .or_default()
                .push((*name).to_string());
        }
        runs.into_values()
            .map(|mut r| {
                r.sort();
                r
            })
            .collect()
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BettingRound {
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub actions: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ends_when: Option<String>,
}

// --- Visibility transitions ---

/// A rule that changes a zone's visibility at runtime (e.g., on phase change).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VisibilityTransitionRule {
    pub zone: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub player: Option<String>,
    pub new_visibility: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub trigger: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub phase: Option<String>,
}

// --- Parsing ---

impl GameDefinition {
    pub fn from_json(json: &str) -> crate::error::Result<Self> {
        let def: Self = serde_json::from_str(json)?;
        def.validate()?;
        Ok(def)
    }

    pub fn from_value(value: serde_json::Value) -> crate::error::Result<Self> {
        let def: Self = serde_json::from_value(value)?;
        def.validate()?;
        Ok(def)
    }

    /// Semantic validation beyond what serde can enforce.
    ///
    /// Checks:
    /// - Players list is non-empty
    /// - Game name is non-empty
    /// - At least one end condition exists
    /// - Grid zones have dimensions
    /// - Turn order player references match game.players
    /// - Movement target_zone references exist
    /// - No empty component names or zone names
    pub fn validate(&self) -> crate::error::Result<()> {
        use crate::error::BaizeError;

        const MAX_PLAYERS: usize = 100;
        const MAX_TOTAL_COMPONENTS: u64 = 10_000;

        // Game name must be non-empty
        if self.game.name.trim().is_empty() {
            return Err(BaizeError::Validation("game name must not be empty".into()));
        }

        // Players: at least one, at most MAX_PLAYERS
        let player_names: Vec<&str> = match &self.game.players {
            Players::Named(names) => {
                if names.is_empty() {
                    return Err(BaizeError::Validation(
                        "game must have at least one player".into(),
                    ));
                }
                if names.len() > MAX_PLAYERS {
                    return Err(BaizeError::Validation(format!(
                        "too many players: {} exceeds maximum ({})",
                        names.len(),
                        MAX_PLAYERS
                    )));
                }
                let mut seen = std::collections::HashSet::new();
                for name in names {
                    if name.trim().is_empty() {
                        return Err(BaizeError::Validation(
                            "player names must not be empty".into(),
                        ));
                    }
                    if !seen.insert(name.as_str()) {
                        return Err(BaizeError::Validation(format!(
                            "duplicate player name {name:?}"
                        )));
                    }
                }
                names.iter().map(|s| s.as_str()).collect()
            }
            Players::Range { min, max } => {
                if *min == 0 {
                    return Err(BaizeError::Validation(
                        "min players must be at least 1".into(),
                    ));
                }
                if *max < *min {
                    return Err(BaizeError::Validation(
                        "max players must be >= min players".into(),
                    ));
                }
                if *max as usize > MAX_PLAYERS {
                    return Err(BaizeError::Validation(format!(
                        "max players {} exceeds maximum ({})",
                        max, MAX_PLAYERS
                    )));
                }
                Vec::new() // can't enumerate at parse time
            }
        };

        // At least one end condition
        if self.end_conditions.is_empty() {
            return Err(BaizeError::Validation(
                "game must have at least one end condition".into(),
            ));
        }

        // Zone names must be non-empty
        for name in self.zones.keys() {
            if name.trim().is_empty() {
                return Err(BaizeError::Validation(
                    "zone names must not be empty".into(),
                ));
            }
        }

        // Grid zones must have dimensions (unless dynamic), and dimensions
        // must be positive and bounded to prevent memory exhaustion.
        const MAX_GRID_DIMENSION: u32 = 1000;
        for (name, zone) in &self.zones {
            if matches!(zone.zone_type, ZoneType::Grid | ZoneType::HexGrid)
                && zone.dimensions.is_none()
                && zone.dynamic != Some(true)
            {
                return Err(BaizeError::Validation(format!(
                    "grid zone {name:?} requires dimensions or dynamic: true"
                )));
            }
            if let Some(ref dims) = zone.dimensions {
                let values: &[u32] = match dims {
                    Dimensions::Grid(arr) => arr.as_slice(),
                    Dimensions::Single(v) => std::slice::from_ref(v),
                };
                for (i, &d) in values.iter().enumerate() {
                    if d == 0 {
                        return Err(BaizeError::Validation(format!(
                            "zone {name:?} dimension[{i}] must be > 0"
                        )));
                    }
                    if d > MAX_GRID_DIMENSION {
                        return Err(BaizeError::Validation(format!(
                            "zone {name:?} dimension[{i}] = {d} exceeds maximum ({MAX_GRID_DIMENSION})"
                        )));
                    }
                }
            }
        }

        // Component names must be non-empty
        for name in self.components.keys() {
            if name.trim().is_empty() {
                return Err(BaizeError::Validation(
                    "component names must not be empty".into(),
                ));
            }
        }

        // Total component count must not exceed MAX_TOTAL_COMPONENTS.
        {
            let player_count = match &self.game.players {
                Players::Named(names) => names.len() as u64,
                Players::Range { max, .. } => *max as u64,
            };
            let mut total: u64 = 0;
            for comp in self.components.values() {
                let base_count: u64 = match &comp.count {
                    Some(ComponentCount::Finite(n)) => *n as u64,
                    Some(ComponentCount::Unlimited(_)) => 1,
                    None => 1,
                };
                let multiplier = match &comp.owner {
                    Some(Owner::PerPlayer(_)) => player_count,
                    _ => 1,
                };
                total = total.saturating_add(base_count.saturating_mul(multiplier));
            }
            if total > MAX_TOTAL_COMPONENTS {
                return Err(BaizeError::Validation(format!(
                    "total component count {} exceeds maximum ({})",
                    total, MAX_TOTAL_COMPONENTS
                )));
            }
        }

        // Movement target_zone references must exist in zones
        for (comp_name, comp) in &self.components {
            for prim in &comp.movement {
                if let Some(ref target) = prim.target_zone {
                    if !self.zones.contains_key(target) {
                        return Err(BaizeError::Validation(format!(
                            "component {comp_name:?} references unknown zone {target:?}"
                        )));
                    }
                }
            }
        }

        // Turn order player references (if named) must match game.players
        if let Some(ref turn_players) = self.turn_order.players {
            if !player_names.is_empty() {
                for tp in turn_players {
                    if !player_names.contains(&tp.as_str()) {
                        return Err(BaizeError::Validation(format!(
                            "turn_order references unknown player {tp:?}"
                        )));
                    }
                }
            }
        }

        // Partnership validation
        if !self.partnerships.is_empty() && !player_names.is_empty() {
            let mut seen_players = std::collections::HashSet::new();
            for team in &self.partnerships {
                for member in team {
                    if !player_names.contains(&member.as_str()) {
                        return Err(BaizeError::Validation(format!(
                            "partnership references unknown player {member:?}"
                        )));
                    }
                    if !seen_players.insert(member.as_str()) {
                        return Err(BaizeError::Validation(format!(
                            "player {member:?} appears in multiple partnerships"
                        )));
                    }
                }
            }
        }

        // Visibility transition validation
        for (i, vt) in self.visibility_transitions.iter().enumerate() {
            if !self.zones.contains_key(&vt.zone) {
                return Err(BaizeError::Validation(format!(
                    "visibility_transitions[{i}] references unknown zone {:?}",
                    vt.zone
                )));
            }
            if vt.new_visibility != "public" && vt.new_visibility != "hidden" {
                return Err(BaizeError::Validation(format!(
                    "visibility_transitions[{i}] has invalid new_visibility {:?} (must be \"public\" or \"hidden\")",
                    vt.new_visibility
                )));
            }
            // A transition is applied when its phase is entered and at no
            // other time, so one without a phase can never fire. Rejecting
            // it here turns a rule that silently does nothing into a parse
            // error. The `trigger` field is a note for a reader and is
            // deliberately not evaluated: the two engines implement
            // different subsets of CEL, and disagreeing about visibility
            // would show two clients different states.
            let Some(ref phase_name) = vt.phase else {
                return Err(BaizeError::Validation(format!(
                    "visibility_transitions[{i}] has no phase, so it could never be applied"
                )));
            };
            if !self.phases.iter().any(|p| p.name == *phase_name) {
                return Err(BaizeError::Validation(format!(
                    "visibility_transitions[{i}] references unknown phase {:?}",
                    phase_name
                )));
            }
        }

        // Every audience a zone names must be one the engine can account
        // for. Before this check a role that was neither "owner", nor
        // "others", nor a seat fell through to a comparison against the
        // viewer's name, failed for everyone, and hid the zone in silence --
        // so a deliberate group and a typo for "owner" were indistinguishable
        // and neither produced an error.
        for (zone_name, zone) in &self.zones {
            let Visibility::Private { private } = &zone.visibility else {
                continue;
            };
            if private == "owner" || private == "others" {
                continue;
            }
            if player_names.contains(&private.as_str()) {
                continue;
            }
            if self.groups.contains_key(private.as_str()) {
                continue;
            }
            return Err(BaizeError::Validation(format!(
                "zone {zone_name:?} is private to {private:?}, which is not \
                 \"owner\", not \"others\", not a declared player and not a \
                 declared group, so the zone would be hidden from everyone"
            )));
        }

        for (group_name, group) in &self.groups {
            if !self.zones.contains_key(&group.determined_by) {
                return Err(BaizeError::Validation(format!(
                    "group {group_name:?} is determined_by {:?}, which is not a \
                     declared zone",
                    group.determined_by
                )));
            }
            let used = self.zones.values().any(|z| {
                matches!(&z.visibility, Visibility::Private { private } if private == group_name)
            });
            if !used {
                return Err(BaizeError::Validation(format!(
                    "group {group_name:?} is declared and no zone is private to \
                     it, so nothing it says can take effect"
                )));
            }
        }

        // Presentation names zones, components and players that must exist.
        //
        // A presentation block changes no rule, so a mistake in one cannot
        // corrupt a game -- it can only fail to draw, silently, in a client
        // nobody is watching with a debugger. That is the argument for
        // checking it here rather than leaving it to each renderer: a
        // misspelled zone name should be caught once, at load, and not
        // become a blank corner of a board in two clients independently.
        if let Some(ref p) = self.presentation {
            for (zone_name, layout) in &p.table {
                if !self.zones.contains_key(zone_name) {
                    return Err(BaizeError::Validation(format!(
                        "presentation.table places zone {zone_name:?}, which is \
                         not a declared zone"
                    )));
                }
                if let Some(ref at) = layout.at {
                    // The schema fixes the length; a hand-built definition
                    // that skipped it still must not reach a renderer.
                    if at.len() != 4 {
                        return Err(BaizeError::Validation(format!(
                            "presentation.table[{zone_name:?}].at must be \
                             [x, y, width, height], got {} values",
                            at.len()
                        )));
                    }
                    if !at.iter().all(|v| v.is_finite()) {
                        return Err(BaizeError::Validation(format!(
                            "presentation.table[{zone_name:?}].at must be finite"
                        )));
                    }
                    if at[2] <= 0.0 || at[3] <= 0.0 {
                        return Err(BaizeError::Validation(format!(
                            "presentation.table[{zone_name:?}].at has width \
                             {} and height {}, both of which must be > 0",
                            at[2], at[3]
                        )));
                    }
                }
                for (site, xy) in &layout.sites {
                    if xy.len() != 2 || !xy.iter().all(|v| v.is_finite()) {
                        return Err(BaizeError::Validation(format!(
                            "presentation.table[{zone_name:?}].sites[{site:?}] \
                             must be a finite [x, y]"
                        )));
                    }
                }
                // `seat` names whose instance of a per-player zone is meant,
                // so it is only meaningful on one, and the two reserved words
                // are the viewer-relative readings.
                if let Some(ref seat) = layout.seat {
                    if !zone_is_per_player(self, zone_name) {
                        return Err(BaizeError::Validation(format!(
                            "presentation.table[{zone_name:?}] names seat \
                             {seat:?}, but that zone is not per_player, so \
                             there is only one of it"
                        )));
                    }
                    let known = seat == "self"
                        || seat == "opponents"
                        || self.groups.contains_key(seat)
                        || player_names.contains(&seat.as_str());
                    if !known {
                        return Err(BaizeError::Validation(format!(
                            "presentation.table[{zone_name:?}] names seat \
                             {seat:?}, which is neither \"self\", \"opponents\", \
                             a declared player, nor a declared group"
                        )));
                    }
                }
            }
            for name in p.appearance.keys() {
                if !self.components.contains_key(name) {
                    return Err(BaizeError::Validation(format!(
                        "presentation.appearance describes {name:?}, which is \
                         not a declared component"
                    )));
                }
            }
            if let Some(ref i) = p.interaction {
                for zone_name in i.gestures.keys() {
                    if !self.zones.contains_key(zone_name) {
                        return Err(BaizeError::Validation(format!(
                            "presentation.interaction.gestures names zone \
                             {zone_name:?}, which is not declared"
                        )));
                    }
                }
                for (action, steps) in &i.sequences {
                    if steps.is_empty() {
                        return Err(BaizeError::Validation(format!(
                            "presentation.interaction.sequences[{action:?}] \
                             has no steps, so it asks for nothing"
                        )));
                    }
                    for (n, step) in steps.iter().enumerate() {
                        let zone = match step.pick {
                            Pick::Component => step.from.as_ref(),
                            Pick::Site => step.in_zone.as_ref(),
                            _ => None,
                        };
                        match (step.pick, zone) {
                            (Pick::Component, None) => {
                                return Err(BaizeError::Validation(format!(
                                    "presentation.interaction.sequences\
                                     [{action:?}] step {n} picks a component \
                                     and says no \"from\" zone"
                                )));
                            }
                            (Pick::Site, None) => {
                                return Err(BaizeError::Validation(format!(
                                    "presentation.interaction.sequences\
                                     [{action:?}] step {n} picks a site and \
                                     says no \"in\" zone"
                                )));
                            }
                            (_, Some(z)) if !self.zones.contains_key(z) => {
                                return Err(BaizeError::Validation(format!(
                                    "presentation.interaction.sequences\
                                     [{action:?}] step {n} names zone {z:?}, \
                                     which is not declared"
                                )));
                            }
                            _ => {}
                        }
                        if step.pick == Pick::Option && step.options.is_empty() {
                            return Err(BaizeError::Validation(format!(
                                "presentation.interaction.sequences[{action:?}] \
                                 step {n} picks an option and offers none"
                            )));
                        }
                        if let Some(ref r) = step.range {
                            if r.len() != 2 || r[0] > r[1] {
                                return Err(BaizeError::Validation(format!(
                                    "presentation.interaction.sequences\
                                     [{action:?}] step {n} has range {r:?}, \
                                     which is not [minimum, maximum]"
                                )));
                            }
                        }
                    }
                }
            }
        }

        // Authority: every argument must name something. The schema enforces
        // the grammar's shape as a pattern; only here is there a definition to
        // resolve references against.
        let mut known: std::collections::HashSet<&str> = self
            .zones
            .keys()
            .chain(self.components.keys())
            .map(String::as_str)
            .collect();
        known.extend(player_names.iter().copied());
        self.authority.check_references(&known)?;
        self.authority.check_classes()?;

        // A phase that declares a server_action is saying the server does that
        // thing, so authority.server_only -- which exists to enumerate exactly
        // what the server does -- must name it. Twenty phases across the corpus
        // declared one that appeared nowhere in the list, and nothing could
        // report it.
        for phase in &self.phases {
            let actions: &[String] = match &phase.server_action {
                Some(ServerAction::Single(a)) => std::slice::from_ref(a),
                Some(ServerAction::Multiple(a)) => a,
                None => &[],
            };
            for action in actions {
                // The declaration may carry arguments or be a CEL expression;
                // what has to appear in the list is the verb.
                let Some((verb, _)) = Authority::parse_entry(action) else {
                    continue;
                };
                if verb.is_empty() || verb.contains(' ') {
                    continue;
                }
                // A wasm: action is satisfied by wasm_required instead: the
                // server runs the module, and the list that names module work
                // is the one that should hold it.
                let lists: &[&Vec<String>] = if verb.starts_with("wasm:") {
                    &[&self.authority.server_only, &self.authority.wasm_required]
                } else {
                    &[&self.authority.server_only]
                };
                let covered = lists.iter().any(|list| {
                    list.iter().any(|e| {
                        Authority::parse_entry(e).is_some_and(|(v, _)| {
                            v == verb || v == verb.trim_start_matches("wasm:")
                        })
                    })
                });
                if !covered {
                    return Err(BaizeError::Validation(format!(
                        "phase {:?} declares server_action {verb:?}, which is not in \
                         authority.server_only",
                        phase.name
                    )));
                }
            }
        }

        Ok(())
    }
}

/// Whether a zone is per-player, looking through the zone's own declaration.
fn zone_is_per_player(def: &GameDefinition, zone_name: &str) -> bool {
    def.zones
        .get(zone_name)
        .and_then(|z| z.per_player)
        .unwrap_or(false)
}
