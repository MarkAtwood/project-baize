"""Headless WebSocket client for Baize game server.

Connects to a running server, performs the hello/welcome handshake,
receives game state, and submits moves programmatically. Designed
for bots, automated testing, and AI research.

Usage::

    client = BaizeClient("ws://localhost:8080", "room-id")
    client.connect()
    state = client.state          # latest game state
    client.submit_move({"action_type": "place", "component_type": "mark",
                        "to": {"zone": "board", "cell": "1,1"}})
    client.disconnect()

The server commits to its randomness seed in the welcome message and reveals
the seed when the game finishes (docs/design.md decision 8). This client keeps every
roll it is told about and checks them all against the seed when it arrives, so
a bot learns that a die it was shown was the die the server had already
committed to. :attr:`BaizeClient.randomness_complaints` holds what did not
check out; it is empty until the reveal, and should be empty after it.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from baize.commitment import verify_roll

PROTOCOL_VERSION = 1


@dataclass
class BaizeClient:
    """Headless game client that connects via WebSocket."""

    server_url: str
    room_id: str
    client_type: str = "bot"
    token: str | None = None

    # Populated after connect
    seat: str = ""
    game_id: str = ""
    state: dict[str, Any] = field(default_factory=dict)
    connected: bool = False

    #: Commitment to the room's randomness seed, from the welcome message.
    randomness_commitment: str = ""
    #: The seed, once the game has finished and the server has revealed it.
    randomness_seed: str = ""
    #: Rolls that did not verify against the revealed seed. Empty is good.
    randomness_complaints: list[str] = field(default_factory=list)

    # Callbacks
    on_state: Callable[[dict[str, Any]], None] | None = None
    on_move_confirmed: Callable[[dict[str, Any]], None] | None = None
    on_move_rejected: Callable[[dict[str, Any]], None] | None = None
    on_error: Callable[[str], None] | None = None

    _ws: Any = field(default=None, repr=False)
    _recv_thread: threading.Thread | None = field(default=None, repr=False)
    _messages: list[dict[str, Any]] = field(default_factory=list, repr=False)
    #: Every roll seen, as (draw, faces, results), kept for the reveal.
    _rolls: list[tuple[int, int, list[int]]] = field(
        default_factory=list, repr=False
    )
    _welcome_event: threading.Event = field(
        default_factory=threading.Event, repr=False
    )
    _sequence: int = field(default=0, repr=False)

    def connect(self, timeout: float = 10.0) -> None:
        """Connect to the server and complete the handshake."""
        import websocket  # type: ignore[import-untyped, import-not-found, unused-ignore]

        ws_url = f"{self.server_url}/ws/{self.room_id}"
        self._welcome_event.clear()
        self._ws = websocket.WebSocket()
        self._ws.settimeout(timeout)
        self._ws.connect(ws_url)

        # Send hello
        hello: dict[str, Any] = {
            "message_type": "hello",
            "protocol_version": PROTOCOL_VERSION,
            "client_type": self.client_type,
        }
        if self.token is not None:
            hello["token"] = self.token
        self._ws.send(json.dumps(hello))

        # Start receive thread
        self._recv_thread = threading.Thread(
            target=self._recv_loop, daemon=True
        )
        self._recv_thread.start()

        # Wait for welcome
        if not self._welcome_event.wait(timeout=timeout):
            self._ws.close()
            raise TimeoutError("did not receive welcome within timeout")

        self.connected = True

    def disconnect(self) -> None:
        """Close the connection."""
        self.connected = False
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                pass
            self._ws = None

    def submit_move(self, action: dict[str, Any]) -> None:
        """Submit a move action to the server."""
        msg = {
            "message_type": "submit_move",
            "game_id": self.game_id,
            "player": self.seat,
            "sequence": self._sequence,
            "action": action,
        }
        self._send(msg)

    def request_random(
        self,
        random_type: str,
        **kwargs: Any,
    ) -> None:
        """Request server-side randomness."""
        msg = {
            "message_type": "request_random",
            "game_id": self.game_id,
            "player": self.seat,
            "random_request": {"random_type": random_type, **kwargs},
        }
        self._send(msg)

    def ready(self, is_ready: bool = True) -> None:
        """Say whether this seat is ready to begin.

        Advisory: the server tracks it to decide when a room is full and
        willing, and shows it to a lobby, but it does not gate moves. A client
        that never says it is ready can still play.
        """
        self._send(
            {
                "message_type": "ready",
                "game_id": self.game_id,
                "player": self.seat,
                "ready": is_ready,
            }
        )

    def pass_turn(self) -> None:
        """Pass the current turn."""
        self.submit_move({"action_type": "pass"})

    def resign(self) -> None:
        """Resign the game."""
        self.submit_move({"action_type": "resign"})

    def wait_for_state(self, timeout: float = 5.0) -> dict[str, Any]:
        """Block until a state_sync is received, then return it."""
        deadline = time.monotonic() + timeout
        initial_state = dict(self.state)
        while time.monotonic() < deadline:
            if self.state != initial_state:
                return dict(self.state)
            time.sleep(0.05)
        return dict(self.state)

    def _send(self, msg: dict[str, Any]) -> None:
        if self._ws is None:
            raise RuntimeError("not connected")
        self._ws.send(json.dumps(msg))

    def _recv_loop(self) -> None:
        while self._ws is not None:
            try:
                raw = self._ws.recv()
                if not raw:
                    break
                data = json.loads(raw)
                self._handle_message(data)
            except Exception:
                break
        self.connected = False

    def _record_roll(self, msg: dict[str, Any]) -> None:
        """Keep a broadcast roll so the reveal can be checked against it.

        Only rolls are kept. A draw takes cards off a deck the seed already
        ordered and a shuffle reorders hidden state, so neither can be checked
        from the broadcast alone; both still come from the committed seed.
        """
        if msg.get("random_type") != "roll":
            return
        draw = msg.get("draw")
        faces = msg.get("faces")
        values = msg.get("random_value")
        if not isinstance(draw, int) or not isinstance(faces, int):
            return
        if not isinstance(values, list) or not all(
            isinstance(v, int) for v in values
        ):
            return
        self._rolls.append((draw, faces, list(values)))

    def _check_randomness(self, msg: dict[str, Any]) -> None:
        """Check every roll seen against the seed the server just revealed.

        Anything that fails goes to :attr:`randomness_complaints` and, if one
        is set, to ``on_error``: a roll that does not verify means the server
        published a value it had not committed to.
        """
        seed = msg.get("seed")
        commitment_ = msg.get("commitment")
        if not isinstance(seed, str) or not isinstance(commitment_, str):
            self._complain("randomness_reveal missing 'seed' or 'commitment'")
            return
        if self.randomness_commitment and commitment_ != self.randomness_commitment:
            self._complain(
                "randomness_reveal names a commitment the welcome did not: "
                f"{commitment_} is not {self.randomness_commitment}"
            )
            return
        self.randomness_seed = seed

        for draw, faces, values in self._rolls:
            if not verify_roll(commitment_, seed, draw, faces, values):
                self._complain(
                    f"draw {draw} published {values} on d{faces}, which the "
                    "revealed seed does not produce"
                )

        draws = msg.get("draws")
        if isinstance(draws, int) and draws < len(self._rolls):
            self._complain(
                f"the reveal counts {draws} draws but {len(self._rolls)} rolls "
                "were broadcast"
            )

    def _complain(self, detail: str) -> None:
        self.randomness_complaints.append(detail)
        if self.on_error is not None:
            self.on_error(detail)

    def _handle_message(self, msg: dict[str, Any]) -> None:
        msg_type = msg.get("message_type", "")
        self._messages.append(msg)

        if msg_type == "welcome":
            seat = msg.get("seat")
            game_id = msg.get("game_id")
            if not seat or not isinstance(seat, str):
                if self.on_error is not None:
                    self.on_error("welcome missing 'seat' field")
                return
            if not game_id or not isinstance(game_id, str):
                if self.on_error is not None:
                    self.on_error("welcome missing 'game_id' field")
                return
            self.seat = seat
            self.game_id = game_id
            self.token = msg.get("token", self.token)
            commitment_ = msg.get("randomness_commitment")
            if isinstance(commitment_, str):
                self.randomness_commitment = commitment_
            self._welcome_event.set()

        elif msg_type == "state_sync":
            full_state = msg.get("full_state")
            if not isinstance(full_state, dict):
                if self.on_error is not None:
                    self.on_error("state_sync missing 'full_state' dict")
                return
            self.state = full_state
            seq = msg.get("sequence")
            if isinstance(seq, int):
                self._sequence = seq
            if self.on_state is not None:
                self.on_state(self.state)

        elif msg_type == "move_confirmed":
            self._sequence = msg.get("sequence", self._sequence)
            # The confirmation carries the resulting state, and for the player
            # who moved it is the only copy they get: the server sends a
            # state_sync to the others and a move_confirmed to the mover, so a
            # client that read state only from state_sync saw its own move
            # appear one move late, and saw a game it won as still running.
            result_state = msg.get("result_state")
            if isinstance(result_state, dict):
                self.state = result_state
                if self.on_state is not None:
                    self.on_state(self.state)
            if self.on_move_confirmed is not None:
                self.on_move_confirmed(msg)

        elif msg_type == "move_rejected":
            if self.on_move_rejected is not None:
                self.on_move_rejected(msg)

        elif msg_type == "random_result":
            self._record_roll(msg)

        elif msg_type == "randomness_reveal":
            self._check_randomness(msg)

        elif msg_type == "error":
            if self.on_error is not None:
                self.on_error(msg.get("detail", str(msg)))
