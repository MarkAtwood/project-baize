/**
 * Checking the server's randomness.
 *
 * docs/design.md decision 8: the server commits to a randomness seed before any
 * player acts, derives every random value in the room from that seed and a
 * draw counter, and reveals the seed when the game finishes. A client that
 * kept the commitment from `welcome`, the `draw` and results from each
 * `random_result`, and the `seed` from `randomness_reveal` can then check that
 * the server published what it had already committed to — which is what stops
 * a server from rolling again when it dislikes a result.
 *
 * The derivation must stay byte for byte identical to
 * `engine/src/commitment.rs` and `python/baize/commitment.py`;
 * `tests/vectors/randomness.json` holds the vectors that keep the three in
 * step, and `src/tests/randomness.test.ts` reads them.
 *
 *     seed_commitment := SHA-256("baize randomness v1" || uint32be(32) || seed)
 *     die(draw, i, f) := 1 + uint64be(SHA-256("baize randomness v1"
 *                                             || uint32be(32) || seed
 *                                             || uint64be(draw)
 *                                             || uint32be(i)
 *                                             || uint32be(f))[0..8]) % f
 *
 * These are async because WebCrypto's digest is: there is no synchronous
 * SHA-256 in a browser without shipping one.
 */

/** Domain separator. A new value for any change to the preimage layout. */
const RANDOMNESS_DOMAIN = "baize randomness v1";

/** Length of a randomness seed, in bytes: a ChaCha20 key. */
export const SEED_LEN = 32;

function concat(parts: readonly Uint8Array[]): Uint8Array {
  const total = parts.reduce((n, p) => n + p.length, 0);
  const out = new Uint8Array(total);
  let at = 0;
  for (const part of parts) {
    out.set(part, at);
    at += part.length;
  }
  return out;
}

function u32be(value: number): Uint8Array {
  const out = new Uint8Array(4);
  new DataView(out.buffer).setUint32(0, value, false);
  return out;
}

function u64be(value: bigint): Uint8Array {
  const out = new Uint8Array(8);
  new DataView(out.buffer).setBigUint64(0, value, false);
  return out;
}

function toHex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

async function sha256(input: Uint8Array): Promise<Uint8Array> {
  // The cast keeps TypeScript happy about ArrayBuffer vs SharedArrayBuffer;
  // a Uint8Array from this module is never shared.
  const digest = await crypto.subtle.digest("SHA-256", input as BufferSource);
  return new Uint8Array(digest);
}

/** The preimage prefix shared by all the randomness derivations. */
function seedPreimage(seed: Uint8Array): Uint8Array {
  if (seed.length !== SEED_LEN) {
    throw new RangeError(`seed must be ${SEED_LEN} bytes, got ${seed.length}`);
  }
  return concat([
    new TextEncoder().encode(RANDOMNESS_DOMAIN),
    u32be(SEED_LEN),
    seed,
  ]);
}

/**
 * Parse a 32-byte seed from lowercase hex, as it travels on the wire.
 *
 * Returns null rather than throwing: the input comes off the wire.
 */
export function parseSeed(hex: string): Uint8Array | null {
  if (hex.length !== SEED_LEN * 2) return null;
  if (!/^[0-9a-f]+$/.test(hex)) return null;
  const out = new Uint8Array(SEED_LEN);
  for (let i = 0; i < SEED_LEN; i += 1) {
    out[i] = Number.parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return out;
}

/** Commit to a randomness seed, as lowercase hex. */
export async function seedCommitment(seed: Uint8Array): Promise<string> {
  return toHex(await sha256(seedPreimage(seed)));
}

/** The generator key for one draw, as lowercase hex. */
export async function drawKey(
  seed: Uint8Array,
  draw: bigint,
): Promise<string> {
  return toHex(await sha256(concat([seedPreimage(seed), u64be(draw)])));
}

/**
 * Die `index` of draw `draw`, a value in `1..=faces`.
 *
 * Throws RangeError if `faces` is below 1: a zero-faced die has no values.
 */
export async function die(
  seed: Uint8Array,
  draw: bigint,
  index: number,
  faces: number,
): Promise<number> {
  if (faces < 1) throw new RangeError(`dice faces must be >= 1, got ${faces}`);
  const digest = await sha256(
    concat([seedPreimage(seed), u64be(draw), u32be(index), u32be(faces)]),
  );
  const word = new DataView(digest.buffer, digest.byteOffset).getBigUint64(
    0,
    false,
  );
  // ponytail: plain modulo, as in the other two implementations. The bias is
  // at most faces / 2^64, below one part in 10^16 for any die a game uses.
  return 1 + Number(word % BigInt(faces));
}

/**
 * Check a revealed seed against its commitment and a roll the server
 * published: the whole client-side verification, in one call.
 *
 * Returns false if the seed is not the hex of 32 bytes, does not match the
 * commitment, or does not reproduce the results. An empty `results` is
 * vacuously true; a caller that must see a roll checks its length.
 */
export async function verifyRoll(
  commitment: string,
  seedHex: string,
  draw: bigint | number,
  faces: number,
  results: readonly number[],
): Promise<boolean> {
  if (faces < 1) return false;
  const seed = parseSeed(seedHex);
  if (seed === null) return false;
  if ((await seedCommitment(seed)) !== commitment) return false;
  const at = BigInt(draw);
  for (let i = 0; i < results.length; i += 1) {
    if (results[i] !== (await die(seed, at, i, faces))) return false;
  }
  return true;
}
