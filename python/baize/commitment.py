"""Commitment preimage for the commit-reveal protocol.

A commitment hides a player's value until every player has committed, and
binds that player to the value afterwards. Both properties depend on what goes
into the hash, not just on the hash itself, so the preimage is built in one
place and used by the commit and reveal paths of both engines.

The encoding follows ``RunCommitmentInput`` of
draft-atwood-mls-zero-trust-services, with Baize's own identifiers in place of
the MLS ones::

    SHA-256( "baize commitment v1"
             || uint64be(round)
             || uint32be(len(player)) || player
             || uint32be(len(nonce))  || nonce
             || uint32be(len(value))  || value )

Each part earns its place:

- The **domain label** keeps a commitment from being mistaken for, or replayed
  as, any other hash this project computes.
- The **round** keeps a commitment from being replayed in a later round of the
  same game. Without it, a player whose value became public in one round and
  who commits the same value in the next publishes that value to anyone who
  kept the old hash.
- The **player** keeps one player from copying another's commitment. A copier
  cannot open a hash that names someone else, and in a game such as
  rock-paper-scissors copying would otherwise force a draw on demand.
- The **length prefixes** make the split between the fields unambiguous.
  Concatenating with a separator does not: with ``value|nonce``, the pairs
  ``("a", "b|c")`` and ``("a|b", "c")`` produce the same hash, so "what was
  committed" would not be well defined for any value that can contain the
  separator.

A commitment is not bound to the game instance, because the engine is a pure
state machine with no identifier for one. That costs nothing here: replaying
your own commitment into another game gains you nothing, and replaying someone
else's fails on the player binding.

This module must stay byte-for-byte identical to ``engine/src/commitment.rs``.
``tests/vectors/commitment.json`` holds the vectors that hold them together.
"""

import hashlib

__all__ = ["DOMAIN", "commitment"]

#: Domain separator. A new value for any change to the preimage layout.
DOMAIN = b"baize commitment v1"


def commitment(round_: int, player: str, nonce: str, value: str) -> str:
    """Compute the commitment for ``value`` under ``nonce``, as lowercase hex.

    ``round_`` is the session's ``commit_round``, read before the commit is
    applied; the reveal reads the same value, because the round advances only
    once every commitment has been opened.

    >>> c = commitment(0, "player1", "5f3a", "rock")
    >>> len(c)
    64
    >>> c == commitment(0, "player2", "5f3a", "rock")
    False
    """
    h = hashlib.sha256()
    h.update(DOMAIN)
    h.update(round_.to_bytes(8, "big"))
    for field in (player, nonce, value):
        encoded = field.encode()
        h.update(len(encoded).to_bytes(4, "big"))
        h.update(encoded)
    return h.hexdigest()
