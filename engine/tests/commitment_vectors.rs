//! Cross-implementation commitment vectors.
//!
//! Loads `tests/vectors/commitment.json` and checks that this engine computes
//! every commitment in it. The Python engine checks the same file, which is
//! what keeps the two preimages identical: a client that commits against one
//! engine must be able to reveal against the other.

use serde::Deserialize;

use baize_engine::commitment::commitment;

#[derive(Deserialize)]
struct Case {
    name: String,
    round: u64,
    player: String,
    nonce: String,
    value: String,
    commitment: String,
}

#[derive(Deserialize)]
struct Vectors {
    test_cases: Vec<Case>,
}

/// Every vector's commitment is reproduced exactly.
#[test]
fn commitment_vectors_match() {
    let raw = include_str!("../../tests/vectors/commitment.json");
    let vectors: Vectors = serde_json::from_str(raw).expect("vectors parse as JSON");
    assert!(!vectors.test_cases.is_empty(), "vectors are not empty");

    for case in &vectors.test_cases {
        let got = commitment(case.round, &case.player, &case.nonce, &case.value);
        assert_eq!(got, case.commitment, "vector {}", case.name);
    }
}

/// The paired vectors that collide under `value|nonce` concatenation have
/// distinct commitments here. This is the property the vectors exist to pin,
/// so it is asserted rather than left implicit in the hex.
#[test]
fn separator_vectors_do_not_collide() {
    let raw = include_str!("../../tests/vectors/commitment.json");
    let vectors: Vectors = serde_json::from_str(raw).expect("vectors parse as JSON");
    let find = |name: &str| {
        vectors
            .test_cases
            .iter()
            .find(|c| c.name == name)
            .unwrap_or_else(|| panic!("vector {name} is present"))
    };
    assert_ne!(
        find("separator_in_nonce").commitment,
        find("separator_in_value").commitment
    );
    assert_ne!(
        find("first_round").commitment,
        find("player_boundary_shift").commitment
    );
}
