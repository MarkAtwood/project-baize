"""Tests for the commit-reveal commitment preimage.

The properties asserted here are the ones the preimage exists to provide: a
commitment is openable only by the player that made it, only in the round it
was made in, and the boundaries between its fields are unambiguous. The last
test reads the cross-implementation vectors that keep this module and
``engine/src/commitment.rs`` in step.
"""

from __future__ import annotations

import json
from pathlib import Path

from baize.commitment import commitment

VECTORS = Path(__file__).parent.parent.parent / "tests" / "vectors" / "commitment.json"


class TestCommitmentFormat:
    """The hash is a lowercase hex SHA-256 digest of a deterministic preimage."""

    def test_is_hex_sha256(self) -> None:
        c = commitment(0, "p1", "nonce", "rock")
        assert len(c) == 64
        assert all(ch in "0123456789abcdef" for ch in c)

    def test_is_deterministic(self) -> None:
        assert commitment(7, "p1", "nonce", "rock") == commitment(
            7, "p1", "nonce", "rock"
        )


class TestCommitmentBinding:
    """Each bound field changes the commitment on its own."""

    def test_round_is_bound(self) -> None:
        assert commitment(0, "p1", "n", "rock") != commitment(1, "p1", "n", "rock")

    def test_player_is_bound(self) -> None:
        assert commitment(0, "p1", "n", "rock") != commitment(0, "p2", "n", "rock")

    def test_nonce_is_bound(self) -> None:
        assert commitment(0, "p1", "n", "rock") != commitment(0, "p1", "other", "rock")

    def test_value_is_bound(self) -> None:
        assert commitment(0, "p1", "n", "rock") != commitment(0, "p1", "n", "paper")


class TestFieldBoundaries:
    """Length prefixes keep the field boundaries unambiguous."""

    def test_separator_in_a_field_does_not_collide(self) -> None:
        # These two pairs produce the same hash under "value|nonce".
        assert commitment(0, "p1", "b|c", "a") != commitment(0, "p1", "c", "a|b")

    def test_shift_across_the_player_boundary_does_not_collide(self) -> None:
        assert commitment(0, "p", "1nonce", "rock") != commitment(
            0, "p1", "nonce", "rock"
        )

    def test_empty_fields_are_distinguished(self) -> None:
        assert commitment(0, "p1", "n", "") != commitment(0, "p1", "", "n")


class TestCrossImplementationVectors:
    """The shared vectors reproduce exactly, which binds both engines."""

    def test_vectors_match(self) -> None:
        doc = json.loads(VECTORS.read_text())
        cases = doc["test_cases"]
        assert cases, "vectors are not empty"
        for case in cases:
            got = commitment(
                case["round"], case["player"], case["nonce"], case["value"]
            )
            assert got == case["commitment"], f"vector {case['name']}"

    def test_separator_vectors_do_not_collide(self) -> None:
        doc = json.loads(VECTORS.read_text())
        by_name = {c["name"]: c["commitment"] for c in doc["test_cases"]}
        assert by_name["separator_in_nonce"] != by_name["separator_in_value"]
        assert by_name["first_round"] != by_name["player_boundary_shift"]
