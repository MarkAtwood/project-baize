#!/usr/bin/env python3
"""Play one game of tic-tac-toe against a running Baize server, and win it.

Called by scripts/smoke-test.sh with the server's base URL. Separate from that
script because driving two WebSocket clients through nine half-moves in bash
would be worse than either part of it.

It uses baize.client, the same client the Python tests use, so what it checks
is the server as a client actually reaches it: the handshake, the seat
assignment, move confirmation, state fan-out, the end condition, and the
randomness reveal that arrives when the game finishes.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "python"))

try:
    from baize.client import BaizeClient  # noqa: E402
except ImportError as missing:  # pragma: no cover - a setup problem, not a bug
    raise SystemExit(
        f"cannot import the Baize client ({missing}). It needs websocket-client:\n"
        f"  pip install {REPO / 'python'}"
    ) from missing

# X takes the top row while O answers in the middle one: the shortest win that
# is still a game, with both seats moving and neither blocking.
MOVES = [
    ("X", "0,0"),
    ("O", "1,0"),
    ("X", "0,1"),
    ("O", "1,1"),
    ("X", "0,2"),
]


def get(url: str) -> object:
    with urllib.request.urlopen(url, timeout=10) as response:  # noqa: S310
        return json.load(response)


def post(url: str, body: object) -> object:
    request = urllib.request.Request(  # noqa: S310
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
        return json.load(response)


def fail(message: str) -> None:
    print(f"    FAILED: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    base = sys.argv[1].rstrip("/")

    definition = get(f"{base}/games/tic-tac-toe.json")
    room = post(f"{base}/rooms", {"definition": definition})
    assert isinstance(room, dict)
    room_id = room["room_id"]
    print(f"    room {room_id}")

    detail = get(f"{base}/rooms/{room_id}")
    assert isinstance(detail, dict)
    seats = [seat["seat"] for seat in detail["seats"]]
    if seats != ["X", "O"]:
        fail(f"expected seats X and O, got {seats}")
    if detail["room_phase"] != "waiting":
        fail(f"a new room should be waiting, not {detail['room_phase']}")
    if len(detail["randomness_commitment"]) != 64:
        fail("a new room should carry a randomness commitment")
    print(f"    committed to its dice: {detail['randomness_commitment'][:16]}...")

    ws = base.replace("http", "ws", 1)
    clients = {}
    for seat in seats:
        client = BaizeClient(server_url=ws, room_id=room_id)
        client.connect()
        if client.seat != seat:
            fail(f"expected to be seated as {seat}, got {client.seat!r}")
        client.ready()
        clients[seat] = client
    print(f"    both seats connected: {', '.join(clients)}")

    detail = get(f"{base}/rooms/{room_id}")
    assert isinstance(detail, dict)
    if not all(seat["connected"] and seat["ready"] for seat in detail["seats"]):
        fail(f"the room should see both seats ready: {detail['seats']}")
    if detail["room_phase"] != "all_ready":
        fail(f"a full ready room should be all_ready, not {detail['room_phase']}")

    try:
        for seat, cell in MOVES:
            clients[seat].submit_move(
                {
                    "action_type": "place",
                    "component_type": "mark",
                    "to": {"zone": "board", "cell": cell},
                }
            )
            clients[seat].wait_for_state(timeout=5.0)
            print(f"    {seat} -> {cell}")

        # The winning move ends the game; both clients should see it, and the
        # one that did not make it should see it too.
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if all(c.state.get("status") == "finished" for c in clients.values()):
                break
            time.sleep(0.05)

        for seat, client in clients.items():
            status = client.state.get("status")
            if status != "finished":
                fail(f"{seat} still sees status {status!r} after the winning move")
            result = client.state.get("result") or {}
            if result.get("outcome") != "win" or result.get("winner") != "X":
                fail(f"{seat} sees result {result!r}, expected a win for X")
            if result.get("condition") != "three_in_a_row":
                fail(f"{seat} sees condition {result.get('condition')!r}")

        # The strongest thing two clients can say to each other: the same
        # history hash means they agree on every move that led here, not just
        # on who won.
        hashes = {seat: c.state.get("history_hash") for seat, c in clients.items()}
        if len(set(hashes.values())) != 1 or not all(hashes.values()):
            fail(f"the seats disagree about the history: {hashes}")
        print(f"    X wins; both seats agree, history {next(iter(hashes.values()))[:16]}...")

        # Finishing reveals the seed. The client verifies every roll it saw
        # against it, and tic-tac-toe rolls nothing, so what this checks is
        # that the reveal arrives at all and that nothing complains.
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if all(c.randomness_seed for c in clients.values()):
                break
            time.sleep(0.05)
        for seat, client in clients.items():
            if not client.randomness_seed:
                fail(f"{seat} never received the randomness reveal")
            if client.randomness_complaints:
                fail(f"{seat} complained: {client.randomness_complaints}")
        print("    seed revealed to both seats, no complaints")
    finally:
        for client in clients.values():
            client.disconnect()

    detail = get(f"{base}/rooms/{room_id}")
    assert isinstance(detail, dict)
    if detail["room_phase"] != "finished":
        fail(f"a won room should read finished, not {detail['room_phase']}")
    print("    the room reports itself finished")


if __name__ == "__main__":
    main()
