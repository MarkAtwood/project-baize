import { describe, it } from "node:test";
import { strict as assert } from "node:assert";

import {
  type RoomDetail,
  apiBase,
  chooseSeat,
  playerCount,
  roomIdFrom,
  socketUrl,
} from "../app-lib.js";

/**
 * The decisions the web app makes before it touches the page.
 *
 * These are the parts that can be wrong without anything crashing: a seat
 * chosen that somebody already has, a WebSocket URL built against the wrong
 * scheme, a room id read from a path that does not name one. The rendering
 * either way is checked by playing a game through the container in
 * scripts/smoke-test.sh.
 */

function room(seats: Array<[string, boolean]>): RoomDetail {
  return {
    room_id: "r",
    game_name: "Tic-Tac-Toe",
    max_players: seats.length,
    seats: seats.map(([seat, connected]) => ({ seat, connected, ready: connected })),
    room_phase: "waiting",
    created_at: 0,
    randomness_commitment: "00".repeat(32),
  };
}

describe("apiBase", () => {
  it("is the page's own origin, because one binary serves both", () => {
    assert.equal(apiBase("https://baize.example", ""), "https://baize.example");
  });

  it("honours ?server= for a page served from somewhere else", () => {
    assert.equal(
      apiBase("http://localhost:3000", "?server=http://localhost:8080"),
      "http://localhost:8080",
    );
  });

  it("drops a trailing slash, so paths join cleanly", () => {
    assert.equal(apiBase("http://x", "?server=http://y:8080/"), "http://y:8080");
  });
});

describe("socketUrl", () => {
  it("follows the API's scheme, so a TLS page does not open a bare socket", () => {
    assert.equal(socketUrl("https://baize.example", "abc"), "wss://baize.example/ws/abc");
    assert.equal(socketUrl("http://localhost:8080", "abc"), "ws://localhost:8080/ws/abc");
  });

  it("escapes the room id rather than pasting it into a URL", () => {
    assert.equal(socketUrl("http://x", "a/b"), "ws://x/ws/a%2Fb");
    assert.equal(socketUrl("http://x", "a b"), "ws://x/ws/a%20b");
  });
});

describe("roomIdFrom", () => {
  it("reads the path a join link uses", () => {
    assert.equal(roomIdFrom("/game/abc123", ""), "abc123");
    assert.equal(roomIdFrom("/game/abc123/", ""), "abc123");
  });

  it("decodes what socketUrl encoded", () => {
    assert.equal(roomIdFrom("/game/a%2Fb", ""), "a/b");
  });

  it("falls back to ?room=, which the older demo page used", () => {
    assert.equal(roomIdFrom("/anything.html", "?room=xyz"), "xyz");
  });

  it("is nothing when the URL names no room", () => {
    assert.equal(roomIdFrom("/", ""), null);
    assert.equal(roomIdFrom("/game", ""), null);
    assert.equal(roomIdFrom("/game/", ""), null);
    // A nested path is not a room id: /ws/ and /games/ are other endpoints.
    assert.equal(roomIdFrom("/game/a/b", ""), null);
  });
});

describe("chooseSeat", () => {
  it("takes the seat the link names", () => {
    assert.equal(chooseSeat(room([["X", true], ["O", false]]), "O"), "O");
  });

  it("takes the first free seat when the link names none", () => {
    assert.equal(chooseSeat(room([["X", true], ["O", false]]), null), "O");
  });

  it("falls back when the named seat is taken, rather than refusing", () => {
    // Reopening your own link after the socket dropped is the common way to
    // land on a seat that reads as taken, and the server decides anyway.
    assert.equal(chooseSeat(room([["X", true], ["O", false]]), "X"), "O");
  });

  it("ignores a seat the game does not have", () => {
    assert.equal(chooseSeat(room([["X", false], ["O", false]]), "Q"), "X");
  });

  it("is nothing when the table is full", () => {
    assert.equal(chooseSeat(room([["X", true], ["O", true]]), null), null);
    assert.equal(chooseSeat(room([["X", true], ["O", true]]), "X"), null);
  });
});

describe("playerCount", () => {
  it("counts named seats", () => {
    assert.equal(playerCount(["X", "O"]), "2 players");
    assert.equal(playerCount(["North", "East", "South", "West"]), "4 players");
  });

  it("reads a range as a range", () => {
    assert.equal(playerCount({ min: 3, max: 6 }), "3–6 players");
  });

  it("does not write a range when there is only one count", () => {
    assert.equal(playerCount({ min: 4, max: 4 }), "4 players");
  });

  it("says nothing rather than something wrong", () => {
    assert.equal(playerCount(null), "");
    assert.equal(playerCount(undefined), "");
    assert.equal(playerCount("two"), "");
    assert.equal(playerCount({ min: 2 }), "");
  });
});
