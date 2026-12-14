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

The server's randomness
-----------------------

A trusted server that rolls dice is trusted twice: once to roll fairly, and
once not to roll again when it dislikes the result. The second is the one a
commitment can remove. Decision 8 of docs/design.md settles it as commit-reveal at
the transport level, and this is its preimage.

The server draws a 32-byte seed when the room opens, publishes
:func:`seed_commitment` in the welcome message before any player has acted, and
derives every random value in the room from that seed and a draw counter. When
the game finishes it reveals the seed. Anyone holding the commitment, the
broadcast results and the revealed seed can recompute the rolls and check that
the server published what it had already committed to::

    seed_commitment := SHA-256( "baize randomness v1"
                                || uint32be(32) || seed )

    draw_key(draw)  := SHA-256( "baize randomness v1"
                                || uint32be(32) || seed
                                || uint64be(draw) )

    die(draw, i, f) := 1 + uint64be( SHA-256( "baize randomness v1"
                                              || uint32be(32) || seed
                                              || uint64be(draw)
                                              || uint32be(i)
                                              || uint32be(f) )[0:8] ) % f

The three preimages have three different lengths, so no value of one can be
read as a value of another.

The **draw counter** gives each randomness-consuming operation its own
independent derivation, indexed by a number that goes on the wire. That is what
makes a roll checkable in another language: a verifier recomputes the hash for
its draw and index, and never has to reproduce the order in which an engine's
generator consumed words. The **index** separates the dice of one roll, and the
**faces** pin how a word is read, so the same word cannot be published as a d6
in one telling and a d20 in another.

What this does not give is a seed no single party chose. The server commits
before play and cannot change its mind afterwards, but it drew the seed alone
and could have drawn it many times before publishing. Removing that is what the
public key run of draft-atwood-mls-zero-trust-services is for, where every
participant contributes; see docs/bindings/mls.md.

This module must stay byte-for-byte identical to ``engine/src/commitment.rs``.
``tests/vectors/commitment.json`` and ``tests/vectors/randomness.json`` hold
the vectors that hold them together.
"""

import hashlib
from collections.abc import Sequence

__all__ = [
    "DOMAIN",
    "RANDOMNESS_DOMAIN",
    "SEED_LEN",
    "commitment",
    "die",
    "draw_key",
    "parse_seed",
    "seed_commitment",
    "verify_roll",
]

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


#: Domain separator for the server's randomness. A new value for any change to
#: the preimage layout.
RANDOMNESS_DOMAIN = b"baize randomness v1"

#: Length of a randomness seed, in bytes: a ChaCha20 key.
SEED_LEN = 32


def _seed_preimage(seed: bytes) -> "hashlib._Hash":
    """Start the preimage shared by all three randomness derivations."""
    if len(seed) != SEED_LEN:
        raise ValueError(f"seed must be {SEED_LEN} bytes, got {len(seed)}")
    h = hashlib.sha256()
    h.update(RANDOMNESS_DOMAIN)
    h.update(SEED_LEN.to_bytes(4, "big"))
    h.update(seed)
    return h


def seed_commitment(seed: bytes) -> str:
    """Commit to a randomness ``seed``, as lowercase hex.

    The server publishes this when the room opens and reveals the seed when the
    game finishes.

    >>> c = seed_commitment(bytes(32))
    >>> len(c)
    64
    >>> c == seed_commitment(bytes([1]) * 32)
    False
    """
    return _seed_preimage(seed).hexdigest()


def draw_key(seed: bytes, draw: int) -> bytes:
    """The generator key for one draw.

    Operations that consume an unpredictable number of words -- a shuffle --
    seed a generator with this instead of deriving words one at a time, so each
    draw still stands on its own.
    """
    h = _seed_preimage(seed)
    h.update(draw.to_bytes(8, "big"))
    return h.digest()


def die(seed: bytes, draw: int, index: int, faces: int) -> int:
    """Die ``index`` of draw ``draw``, a value in ``1..=faces``.

    Raises :class:`ValueError` if ``faces`` is zero: a zero-faced die has no
    values to return.

    >>> 1 <= die(bytes(32), 0, 0, 6) <= 6
    True
    """
    if faces < 1:
        raise ValueError(f"dice faces must be >= 1, got {faces}")
    h = _seed_preimage(seed)
    h.update(draw.to_bytes(8, "big"))
    h.update(index.to_bytes(4, "big"))
    h.update(faces.to_bytes(4, "big"))
    word = int.from_bytes(h.digest()[:8], "big")
    # ponytail: plain modulo, not rejection sampling. The bias is at most
    # faces / 2**64 -- below 1 part in 10**16 for any die a game uses -- and
    # rejection sampling would make the derivation harder to reimplement in a
    # verifying client, which is the property being bought here. Upgrade path
    # if a caller ever needs an unbiased range wider than a die:
    # rejection-sample over successive 8-byte windows of the digest.
    return 1 + word % faces


def parse_seed(hex_: str) -> bytes | None:
    """Parse a 32-byte seed from lowercase hex, as it travels on the wire.

    Returns ``None`` rather than raising, because the input comes off the wire.

    >>> parse_seed("ab" * 32) == bytes([0xAB]) * 32
    True
    >>> parse_seed("short") is None
    True
    """
    if len(hex_) != SEED_LEN * 2:
        return None
    try:
        return bytes.fromhex(hex_)
    except ValueError:
        return None


def verify_roll(
    commitment_: str,
    seed_hex: str,
    draw: int,
    faces: int,
    results: Sequence[int],
) -> bool:
    """Check a revealed seed against its commitment and a published roll.

    Returns ``False`` if the seed is not the hex of 32 bytes, does not match
    ``commitment_``, or does not reproduce ``results``.

    >>> seed = bytes([7]) * 32
    >>> roll = [die(seed, 3, i, 6) for i in range(2)]
    >>> verify_roll(seed_commitment(seed), seed.hex(), 3, 6, roll)
    True
    >>> verify_roll(seed_commitment(seed), seed.hex(), 3, 6, [6, 6])
    False
    """
    if faces < 1:
        return False
    seed = parse_seed(seed_hex)
    if seed is None or seed_commitment(seed) != commitment_:
        return False
    return all(got == die(seed, draw, i, faces) for i, got in enumerate(results))
