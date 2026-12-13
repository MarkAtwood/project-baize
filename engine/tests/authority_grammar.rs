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
        trust_mode: None,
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
