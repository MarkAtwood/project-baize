import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { strict as assert } from "node:assert";

import {
  SEED_LEN,
  die,
  drawKey,
  parseSeed,
  seedCommitment,
  verifyRoll,
} from "../randomness.js";

/**
 * The cross-implementation vectors, which the Rust and Python engines also
 * check. These are what keep a player's verdict the same whichever client
 * they use: see `engine/tests/randomness_vectors.rs` and
 * `python/tests/test_randomness_commitment.py`.
 *
 * The path is relative to the bundled test in `client/dist/tests/`, which is
 * where `npm test` runs it from.
 */
interface Vector {
  readonly name: string;
  readonly seed: string;
  /** A decimal string: see `drawOf`. */
  readonly draw: string;
  readonly faces: number;
  readonly seed_commitment: string;
  readonly draw_key: string;
  readonly roll: readonly number[];
}

const VECTORS: readonly Vector[] = JSON.parse(
  readFileSync(
    new URL("../../../tests/vectors/randomness.json", import.meta.url),
    "utf8",
  ),
).test_cases;

/**
 * The draw counter. The vectors carry it as a decimal string because one of
 * them pins the largest value a uint64 holds, which a JSON number cannot
 * carry into a reader whose numbers are IEEE doubles -- this one. On the wire
 * a draw is an ordinary JSON number, exact for every count a room can reach.
 */
function drawOf(v: Vector): bigint {
  return BigInt(v.draw);
}

describe("randomness vectors", () => {
  it("are not empty", () => {
    assert.ok(VECTORS.length > 0);
  });

  for (const v of VECTORS) {
    it(`reproduces ${v.name}`, async () => {
      const seed = parseSeed(v.seed);
      assert.notEqual(seed, null, "vector seed is 32 bytes of hex");
      assert.equal(await seedCommitment(seed!), v.seed_commitment);
      assert.equal(await drawKey(seed!, drawOf(v)), v.draw_key);

      const rolled: number[] = [];
      for (let i = 0; i < v.roll.length; i += 1) {
        rolled.push(await die(seed!, drawOf(v), i, v.faces));
      }
      assert.deepEqual(rolled, [...v.roll]);
    });

    it(`verifies ${v.name} under its own seed only`, async () => {
      assert.ok(
        await verifyRoll(
          v.seed_commitment,
          v.seed,
          drawOf(v),
          v.faces,
          v.roll,
        ),
      );
      for (const other of VECTORS) {
        if (other.seed === v.seed) continue;
        assert.equal(
          await verifyRoll(
            v.seed_commitment,
            other.seed,
            drawOf(v),
            v.faces,
            v.roll,
          ),
          false,
          `${v.name} verified under ${other.name}'s seed`,
        );
      }
    });
  }
});

describe("seed parsing", () => {
  it("round-trips lowercase hex", () => {
    const hex = "ab".repeat(SEED_LEN);
    const seed = parseSeed(hex);
    assert.notEqual(seed, null);
    assert.equal(seed!.length, SEED_LEN);
    assert.ok(seed!.every((b) => b === 0xab));
  });

  for (const bad of ["", "ab".repeat(31), "ab".repeat(33), "zz".repeat(32), "AB".repeat(32)]) {
    it(`rejects ${JSON.stringify(bad.slice(0, 12))}`, () => {
      assert.equal(parseSeed(bad), null);
    });
  }
});

describe("verifyRoll", () => {
  const seed = "05".repeat(SEED_LEN);
  let commitment: string;
  let roll: number[];

  const setup = async () => {
    const bytes = parseSeed(seed)!;
    commitment = await seedCommitment(bytes);
    roll = [];
    for (let i = 0; i < 3; i += 1) roll.push(await die(bytes, 4n, i, 6));
  };

  it("accepts the honest roll", async () => {
    await setup();
    assert.ok(await verifyRoll(commitment, seed, 4, 6, roll));
  });

  it("rejects a substituted seed", async () => {
    await setup();
    assert.equal(await verifyRoll(commitment, "06".repeat(SEED_LEN), 4, 6, roll), false);
  });

  it("rejects another draw's roll", async () => {
    await setup();
    assert.equal(await verifyRoll(commitment, seed, 5, 6, roll), false);
  });

  it("rejects a die of other faces", async () => {
    await setup();
    assert.equal(await verifyRoll(commitment, seed, 4, 20, roll), false);
  });

  it("rejects an invented roll", async () => {
    await setup();
    assert.equal(await verifyRoll(commitment, seed, 4, 6, [6, 6, 6]), false);
  });

  it("rejects a faceless die", async () => {
    await setup();
    assert.equal(await verifyRoll(commitment, seed, 4, 0, roll), false);
  });

  it("rejects a malformed seed", async () => {
    await setup();
    assert.equal(await verifyRoll(commitment, "nonsense", 4, 6, roll), false);
  });

  it("is vacuously true for an empty roll", async () => {
    await setup();
    assert.ok(await verifyRoll(commitment, seed, 0, 6, []));
  });

  it("throws for a faceless die asked of it directly", async () => {
    const bytes = parseSeed(seed)!;
    await assert.rejects(() => die(bytes, 0n, 0, 0), RangeError);
  });
});
