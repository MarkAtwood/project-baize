//! Cross-implementation randomness vectors.
//!
//! Loads `tests/vectors/randomness.json` and checks that this engine derives
//! every value in it. The Python engine checks the same file, which is what
//! keeps the two derivations identical: a client that verifies a roll against
//! one engine must reach the same verdict against the other.

use serde::Deserialize;

use baize_engine::commitment::{die, draw_key, parse_seed, seed_commitment, verify_roll};

#[derive(Deserialize)]
struct Case {
    name: String,
    seed: String,
    /// A decimal string, not a number: one vector pins the largest value a
    /// u64 holds, which a JSON number cannot carry into a reader whose
    /// numbers are doubles. See the vectors file's note.
    draw: String,
    faces: u32,
    seed_commitment: String,
    draw_key: String,
    roll: Vec<u32>,
}

#[derive(Deserialize)]
struct Vectors {
    test_cases: Vec<Case>,
}

fn vectors() -> Vectors {
    let raw = include_str!("../../tests/vectors/randomness.json");
    serde_json::from_str(raw).expect("vectors parse as JSON")
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn draw_of(case: &Case) -> u64 {
    case.draw
        .parse()
        .unwrap_or_else(|_| panic!("vector {} has a u64 draw", case.name))
}

/// Every vector's commitment, draw key and roll is reproduced exactly.
#[test]
fn randomness_vectors_match() {
    let vectors = vectors();
    assert!(!vectors.test_cases.is_empty(), "vectors are not empty");

    for case in &vectors.test_cases {
        let seed = parse_seed(&case.seed).expect("vector seed is 32 bytes of hex");
        assert_eq!(
            seed_commitment(&seed),
            case.seed_commitment,
            "commitment of vector {}",
            case.name
        );
        assert_eq!(
            hex(&draw_key(&seed, draw_of(case))),
            case.draw_key,
            "draw key of vector {}",
            case.name
        );
        let rolled: Vec<u32> = (0..case.roll.len() as u32)
            .map(|i| die(&seed, draw_of(case), i, case.faces))
            .collect();
        assert_eq!(rolled, case.roll, "roll of vector {}", case.name);
    }
}

/// Every vector verifies as published, and fails under a seed from another
/// vector. This is the check a client actually runs.
#[test]
fn every_vector_verifies_only_under_its_own_seed() {
    let vectors = vectors();

    for case in &vectors.test_cases {
        assert!(
            verify_roll(
                &case.seed_commitment,
                &case.seed,
                draw_of(case),
                case.faces,
                &case.roll
            ),
            "vector {} does not verify under its own seed",
            case.name
        );

        for other in &vectors.test_cases {
            if other.seed == case.seed {
                continue;
            }
            assert!(
                !verify_roll(
                    &case.seed_commitment,
                    &other.seed,
                    draw_of(case),
                    case.faces,
                    &case.roll
                ),
                "vector {} verified under {}'s seed",
                case.name,
                other.name
            );
        }
    }
}
