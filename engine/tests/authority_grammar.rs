//! The authority grammar, and the reference check it exists to support.
//!
//! An authority entry is one of two things. An operation is a verb and
//! parenthesised arguments; a capability is a bare name for an aspect of the
//! game whose verifiability is being claimed. Only operations have
//! references, and before this check nothing resolved them: `games/root.json`
//! listed `roll(battle_dice)` for as long as no `battle_dice` existed,
//! because the test covering it asserted that some entry contained "roll".

use baize_engine::definition::Authority;
use std::collections::HashSet;

fn authority(server_only: &[&str], parameters: &[&str]) -> Authority {
    Authority {
        server_only: server_only.iter().map(|s| s.to_string()).collect(),
        client_verifiable: Vec::new(),
        wasm_required: Vec::new(),
        parameters: parameters.iter().map(|s| s.to_string()).collect(),
        classes: Default::default(),
    }
}

#[test]
fn bare_name_is_a_capability_with_no_arguments() {
    let (verb, atoms) = Authority::parse_entry("battle_resolution").unwrap();
    assert_eq!(verb, "battle_resolution");
    assert!(atoms.is_empty());
}

#[test]
fn operation_yields_its_verb_and_arguments() {
    let (verb, atoms) = Authority::parse_entry("deal(draw_deck, hand, 2)").unwrap();
    assert_eq!(verb, "deal");
    assert_eq!(atoms, vec!["draw_deck", "hand", "2"]);
}

#[test]
fn named_argument_yields_its_value_not_its_label() {
    // count is part of the verb's shape, not a reference to anything.
    let (_, atoms) = Authority::parse_entry("draw(deck, hand, count:1)").unwrap();
    assert_eq!(atoms, vec!["deck", "hand", "1"]);
}

#[test]
fn flow_yields_both_ends() {
    let (_, atoms) = Authority::parse_entry("move(checker, bar -> board)").unwrap();
    assert_eq!(atoms, vec!["checker", "bar", "board"]);
}

#[test]
fn path_stays_whole_for_the_caller_to_resolve_by_its_head() {
    let (_, atoms) = Authority::parse_entry("resolve_fire(board/cell)").unwrap();
    assert_eq!(atoms, vec!["board/cell"]);
}

#[test]
fn wasm_verb_keeps_its_prefix() {
    let (verb, atoms) = Authority::parse_entry("wasm:score_features(board)").unwrap();
    assert_eq!(verb, "wasm:score_features");
    assert_eq!(atoms, vec!["board"]);
}

#[test]
fn empty_argument_list_is_an_operation_with_no_arguments() {
    let (verb, atoms) = Authority::parse_entry("fold()").unwrap();
    assert_eq!(verb, "fold");
    assert!(atoms.is_empty());
}

#[test]
fn counts_and_dice_are_literals_but_names_are_not() {
    for literal in ["2", "30", "2d6", "1d20"] {
        assert!(
            Authority::is_literal(literal),
            "{literal} should be a literal"
        );
    }
    for name in ["deck", "board", "d_deck", "hand2"] {
        assert!(
            !Authority::is_literal(name),
            "{name} should not be a literal"
        );
    }
}

#[test]
fn a_name_that_resolves_to_nothing_is_rejected() {
    // The Root bug exactly: authority listed roll(battle_dice) and no
    // battle_dice component or zone existed anywhere.
    let known = HashSet::from(["map"]);
    let err = authority(&["roll(battle_dice)"], &[])
        .check_references(&known)
        .unwrap_err();
    assert!(err.to_string().contains("battle_dice"), "{err}");
}

#[test]
fn a_declared_parameter_passes_and_an_undeclared_one_does_not() {
    // Without the parameters list a typo and a parameter look alike, which is
    // why declaring them is what gives the check teeth.
    let known = HashSet::from(["routes"]);
    authority(&["claim(route)"], &["route"])
        .check_references(&known)
        .expect("declared parameter should pass");
    assert!(
        authority(&["claim(route)"], &[])
            .check_references(&known)
            .is_err()
    );
}

#[test]
fn a_path_resolves_by_its_head() {
    let known = HashSet::from(["board"]);
    authority(&["resolve_fire(board/cell)"], &[])
        .check_references(&known)
        .expect("board/cell should resolve against board");
    assert!(
        authority(&["resolve_fire(grid/cell)"], &[])
            .check_references(&known)
            .is_err()
    );
}

#[test]
fn literals_need_no_declaration() {
    let known = HashSet::from(["deck", "hand"]);
    authority(&["deal(deck, hand, 2)", "roll(2d6)"], &[])
        .check_references(&known)
        .expect("counts and dice are literals");
}

#[test]
fn capabilities_carry_no_references_to_check() {
    let mut a = authority(&[], &[]);
    a.client_verifiable = vec!["battle_resolution".into(), "scoring".into()];
    a.check_references(&HashSet::new())
        .expect("a capability names no zone");
}

#[test]
fn every_list_is_checked_not_just_the_first() {
    let mut a = authority(&[], &[]);
    a.wasm_required = vec!["wasm:score(nowhere)".into()];
    let err = a.check_references(&HashSet::from(["board"])).unwrap_err();
    assert!(err.to_string().contains("nowhere"), "{err}");
}

// --- Classes of trust ---------------------------------------------------
//
// Every server_only entry says what class of trust it needs, and only a
// server_only entry may: an operation that needs no trust does not belong in
// server_only at all, so it has no class there either. Six entries in the
// catalogue had to be moved out before this could hold, which is what the
// check is for.

use baize_engine::definition::TRUST_CLASSES;
use std::collections::BTreeMap;

fn classified(server_only: &[&str], classes: &[(&str, &[&str])]) -> Authority {
    let mut a = authority(server_only, &[]);
    a.classes = classes
        .iter()
        .map(|(c, es)| {
            (
                (*c).to_string(),
                es.iter().map(|e| (*e).to_string()).collect(),
            )
        })
        .collect::<BTreeMap<_, _>>();
    a
}

#[test]
fn every_server_only_entry_classified_is_accepted() {
    let a = classified(
        &["shuffle(deck)", "roll(2d6)"],
        &[
            ("hidden_state", &["shuffle(deck)"]),
            ("public_randomness", &["roll(2d6)"]),
        ],
    );
    assert!(a.check_classes().is_ok());
}

#[test]
fn an_unclassified_server_only_entry_is_an_error() {
    // The check the classes exist for. Before it, an operation could sit in
    // server_only with nothing said about what trust it needed, and no
    // transport could tell what to open for it.
    let a = classified(
        &["shuffle(deck)", "roll(2d6)"],
        &[("hidden_state", &["shuffle(deck)"])],
    );
    let err = a.check_classes().unwrap_err().to_string();
    assert!(err.contains("roll(2d6)"), "{err}");
    assert!(err.contains("no class"), "{err}");
}

#[test]
fn a_class_outside_the_vocabulary_is_an_error() {
    // The vocabulary is closed so that a class is arguable: a reviewer can
    // say "that is not hidden state, it is a query over it" and be making a
    // checkable claim.
    let a = classified(&["shuffle(deck)"], &[("mental_poker", &["shuffle(deck)"])]);
    let err = a.check_classes().unwrap_err().to_string();
    assert!(err.contains("mental_poker"), "{err}");
}

#[test]
fn classifying_something_not_in_server_only_is_an_error() {
    // This is what catches the attempt to keep a no-trust operation in the
    // declaration by giving it a class: there is no class for needing nothing.
    let a = classified(&["shuffle(deck)"], &[("hidden_state", &["reorder_players"])]);
    let err = a.check_classes().unwrap_err().to_string();
    assert!(err.contains("reorder_players"), "{err}");
    assert!(err.contains("server_only"), "{err}");
}

#[test]
fn one_operation_gets_one_class() {
    let a = classified(
        &["resolve_combat"],
        &[
            ("hidden_state", &["resolve_combat"]),
            ("hidden_state_query", &["resolve_combat"]),
        ],
    );
    let err = a.check_classes().unwrap_err().to_string();
    assert!(err.contains("two classes"), "{err}");
}

#[test]
fn a_game_needing_no_trust_needs_no_classes() {
    let a = classified(&[], &[]);
    assert!(a.check_classes().is_ok());
}

#[test]
fn the_vocabulary_holds_the_seven_classes() {
    assert_eq!(TRUST_CLASSES.len(), 7);
    assert!(TRUST_CLASSES.contains(&"hidden_state"));
    assert!(TRUST_CLASSES.contains(&"hidden_state_query"));
}

// --- Runs ---------------------------------------------------------------

#[test]
fn a_run_spans_every_zone_an_operation_links() {
    // Mahjong is the case the derivation exists for. The wall and the dead
    // wall look like two decks and are one, because reserve(wall, dead_wall)
    // moves positions from the first into the second: anything that opened
    // them as separate runs could not carry that operation. Grouping by an
    // operation's first argument gets exactly this wrong.
    let a = classified(
        &[
            "shuffle(wall)",
            "deal(wall, hand)",
            "reserve(wall, dead_wall)",
            "draw(dead_wall, hand)",
        ],
        &[(
            "hidden_state",
            &[
                "shuffle(wall)",
                "deal(wall, hand)",
                "reserve(wall, dead_wall)",
                "draw(dead_wall, hand)",
            ],
        )],
    );
    let known: HashSet<&str> = ["wall", "dead_wall", "hand"].into_iter().collect();
    let runs = a.runs(&known);
    assert_eq!(runs.len(), 1, "one deck, one run: {runs:?}");
    assert_eq!(runs[0], vec!["dead_wall", "hand", "wall"]);
}

#[test]
fn two_unlinked_decks_are_two_runs() {
    // Pandemic's player deck and infection deck never exchange positions, so
    // a transport must open them separately. Five games in the catalogue have
    // more than one run, and two of those need three.
    let a = classified(
        &[
            "shuffle(player_deck)",
            "draw(player_deck, hand)",
            "shuffle(infection_deck)",
            "draw(infection_deck, board)",
        ],
        &[(
            "hidden_state",
            &[
                "shuffle(player_deck)",
                "draw(player_deck, hand)",
                "shuffle(infection_deck)",
                "draw(infection_deck, board)",
            ],
        )],
    );
    let known: HashSet<&str> = ["player_deck", "infection_deck", "hand", "board"]
        .into_iter()
        .collect();
    let mut runs = a.runs(&known);
    runs.sort();
    assert_eq!(runs, vec![vec!["board", "infection_deck"], vec!["hand", "player_deck"]]);
}

#[test]
fn a_game_with_no_hidden_state_opens_no_run() {
    let a = classified(&["roll(2d6)"], &[("public_randomness", &["roll(2d6)"])]);
    assert!(a.runs(&HashSet::new()).is_empty());
}

#[test]
fn a_run_holds_only_declared_names() {
    // A count is part of the verb's shape, not a zone, and must not become a
    // member of the run.
    let a = classified(
        &["deal(deck, hand, count:5)"],
        &[("hidden_state", &["deal(deck, hand, count:5)"])],
    );
    let known: HashSet<&str> = ["deck", "hand"].into_iter().collect();
    assert_eq!(a.runs(&known), vec![vec!["deck", "hand"]]);
}
