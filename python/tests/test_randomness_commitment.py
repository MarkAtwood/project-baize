"""Tests for the server's randomness commit-reveal preimage.

docs/design.md decision 8 settles server randomness as commit-reveal at the
transport level: the server publishes a commitment to its seed before any
player acts and reveals the seed when the game finishes. The properties
asserted here are the ones that make it worth having -- a published roll cannot
be told differently afterwards, and every field that would let it be told
differently is bound into the hash -- plus the cross-implementation vectors
that keep this module and ``engine/src/commitment.rs`` in step.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baize.commitment import (
    SEED_LEN,
    die,
    draw_key,
    parse_seed,
    seed_commitment,
    verify_roll,
)

VECTORS = Path(__file__).parent.parent.parent / "tests" / "vectors" / "randomness.json"

CASES = json.loads(VECTORS.read_text())["test_cases"]
CASE_IDS = [c["name"] for c in CASES]


def draw_of(case: dict) -> int:
    """The draw counter, which the vectors carry as a decimal string.

    One vector pins the largest value a uint64 holds, which a JSON number
    cannot carry into a reader whose numbers are IEEE doubles.
    """
    return int(case["draw"])


class TestDerivation:
    """Every die lands in range, and the degenerate cases are not special."""

    @pytest.mark.parametrize("faces", [1, 2, 4, 6, 8, 10, 12, 20, 100])
    def test_dice_are_in_range(self, faces: int) -> None:
        seed = bytes([3]) * SEED_LEN
        for index in range(64):
            assert 1 <= die(seed, 0, index, faces) <= faces

    def test_a_one_faced_die_always_shows_one(self) -> None:
        assert die(bytes(SEED_LEN), 0, 0, 1) == 1

    def test_a_zero_faced_die_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="faces must be >= 1"):
            die(bytes(SEED_LEN), 0, 0, 0)

    def test_a_seed_of_the_wrong_length_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="seed must be 32 bytes"):
            seed_commitment(b"short")


class TestBinding:
    """Each bound field changes the derivation on its own.

    Without the draw the server could republish one roll as another; without
    the index every die of a roll would show the same face; without the faces
    the same word could be read as a d6 in one telling and a d20 in the next.
    """

    seed = bytes([9]) * SEED_LEN

    def test_draw_is_bound(self) -> None:
        assert die(self.seed, 0, 0, 100) != die(self.seed, 1, 0, 100)

    def test_index_is_bound(self) -> None:
        assert die(self.seed, 0, 0, 100) != die(self.seed, 0, 1, 100)

    def test_seed_is_bound(self) -> None:
        assert die(self.seed, 0, 0, 100) != die(bytes([8]) * SEED_LEN, 0, 0, 100)

    def test_faces_are_bound(self) -> None:
        # faces change the word, not only the reduction: a d100 and a d99
        # reading the same word would usually agree, these do not.
        assert not all(
            die(self.seed, 0, i, 100) == die(self.seed, 0, i, 99) for i in range(16)
        )

    def test_the_three_derivations_are_separated(self) -> None:
        assert seed_commitment(self.seed) != draw_key(self.seed, 0).hex()

    def test_draw_keys_differ_by_draw(self) -> None:
        assert draw_key(self.seed, 0) != draw_key(self.seed, 1)
        assert draw_key(self.seed, 7) == draw_key(self.seed, 7)


class TestSeedOnTheWire:
    """Hex parsing accepts what the wire carries and rejects the rest."""

    def test_round_trips(self) -> None:
        seed = bytes([0xAB]) * SEED_LEN
        assert parse_seed(seed.hex()) == seed

    @pytest.mark.parametrize(
        "bad", ["", "ab" * 31, "ab" * 33, "zz" * 32, "AB" * 32 + "x"]
    )
    def test_rejects_malformed(self, bad: str) -> None:
        assert parse_seed(bad) is None


class TestVerification:
    """Verification accepts the honest roll and rejects every other story."""

    seed = bytes([5]) * SEED_LEN

    @property
    def roll(self) -> list[int]:
        return [die(self.seed, 4, i, 6) for i in range(3)]

    def test_accepts_the_honest_roll(self) -> None:
        assert verify_roll(seed_commitment(self.seed), self.seed.hex(), 4, 6, self.roll)

    def test_rejects_a_substituted_seed(self) -> None:
        other = (bytes([6]) * SEED_LEN).hex()
        assert not verify_roll(seed_commitment(self.seed), other, 4, 6, self.roll)

    def test_rejects_another_draws_roll(self) -> None:
        assert not verify_roll(
            seed_commitment(self.seed), self.seed.hex(), 5, 6, self.roll
        )

    def test_rejects_a_die_of_other_faces(self) -> None:
        assert not verify_roll(
            seed_commitment(self.seed), self.seed.hex(), 4, 20, self.roll
        )

    def test_rejects_an_invented_roll(self) -> None:
        assert not verify_roll(
            seed_commitment(self.seed), self.seed.hex(), 4, 6, [6, 6, 6]
        )

    @pytest.mark.parametrize("bad_faces", [0, -1])
    def test_rejects_a_faceless_die(self, bad_faces: int) -> None:
        assert not verify_roll(
            seed_commitment(self.seed), self.seed.hex(), 4, bad_faces, self.roll
        )

    def test_rejects_a_malformed_seed(self) -> None:
        assert not verify_roll(seed_commitment(self.seed), "nonsense", 4, 6, self.roll)

    def test_an_empty_roll_is_vacuous(self) -> None:
        # Nothing to check. Callers that must see a roll check its length.
        assert verify_roll(seed_commitment(self.seed), self.seed.hex(), 0, 6, [])


class TestTheVectorsHold:
    """The cross-implementation vectors, which the Rust engine also checks.

    These are what keep a client's verdict the same whichever engine it talks
    to. ``engine/tests/randomness_vectors.rs`` reads the same file.
    """

    def test_vectors_are_not_empty(self) -> None:
        assert CASES

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_commitment_matches(self, case: dict) -> None:
        seed = parse_seed(case["seed"])
        assert seed is not None
        assert seed_commitment(seed) == case["seed_commitment"]

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_draw_key_matches(self, case: dict) -> None:
        seed = parse_seed(case["seed"])
        assert seed is not None
        assert draw_key(seed, draw_of(case)).hex() == case["draw_key"]

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_roll_matches(self, case: dict) -> None:
        seed = parse_seed(case["seed"])
        assert seed is not None
        rolled = [
            die(seed, draw_of(case), i, case["faces"])
            for i in range(len(case["roll"]))
        ]
        assert rolled == case["roll"]

    @pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
    def test_verifies_under_its_own_seed_only(self, case: dict) -> None:
        assert verify_roll(
            case["seed_commitment"],
            case["seed"],
            draw_of(case),
            case["faces"],
            case["roll"],
        )
        for other in CASES:
            if other["seed"] == case["seed"]:
                continue
            assert not verify_roll(
                case["seed_commitment"],
                other["seed"],
                draw_of(case),
                case["faces"],
                case["roll"],
            )
