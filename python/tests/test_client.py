"""Tests for the headless BaizeClient message handling."""

import json

import pytest

from baize.client import BaizeClient, PROTOCOL_VERSION
from baize.commitment import SEED_LEN, die, seed_commitment


class TestHandshake:
    def test_welcome_sets_seat_and_token(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        client._handle_message({
            "message_type": "welcome",
            "protocol_version": PROTOCOL_VERSION,
            "server_version": "0.1.0",
            "seat": "white",
            "game_id": "test-room",
            "token": "abc123",
        })
        assert client.seat == "white"
        assert client.game_id == "test-room"
        assert client.token == "abc123"
        assert client._welcome_event.is_set()

    def test_welcome_preserves_existing_token_if_not_provided(self) -> None:
        client = BaizeClient(
            server_url="ws://localhost:8080", room_id="test", token="old-token"
        )
        client._handle_message({
            "message_type": "welcome",
            "seat": "black",
            "game_id": "room-2",
        })
        assert client.seat == "black"
        assert client.token == "old-token"


class TestStateSync:
    def test_state_sync_updates_state(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        state_received: list[dict] = []  # type: ignore[type-arg]
        client.on_state = lambda s: state_received.append(s)

        client._handle_message({
            "message_type": "state_sync",
            "game_id": "test",
            "sequence": 5,
            "full_state": {"status": "in_progress", "turn": "white"},
        })
        assert client.state == {"status": "in_progress", "turn": "white"}
        assert client._sequence == 5
        assert len(state_received) == 1

    def test_state_sync_without_callback(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        client._handle_message({
            "message_type": "state_sync",
            "sequence": 1,
            "full_state": {"turn": "X"},
        })
        assert client.state == {"turn": "X"}


class TestMoveMessages:
    def test_move_confirmed_updates_sequence(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        confirmed: list[dict] = []  # type: ignore[type-arg]
        client.on_move_confirmed = lambda m: confirmed.append(m)

        client._handle_message({
            "message_type": "move_confirmed",
            "game_id": "test",
            "sequence": 3,
        })
        assert client._sequence == 3
        assert len(confirmed) == 1

    def test_move_rejected_callback(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        rejections: list[dict] = []  # type: ignore[type-arg]
        client.on_move_rejected = lambda m: rejections.append(m)

        client._handle_message({
            "message_type": "move_rejected",
            "game_id": "test",
            "reason": "not your turn",
        })
        assert len(rejections) == 1
        assert rejections[0]["reason"] == "not your turn"


class TestErrorHandling:
    def test_error_callback(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        errors: list[str] = []
        client.on_error = lambda e: errors.append(e)

        client._handle_message({
            "message_type": "error",
            "error_code": "rate_limited",
            "detail": "too many messages",
        })
        assert errors == ["too many messages"]

    def test_unknown_message_stored(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        client._handle_message({"message_type": "unknown_type", "data": 42})
        assert len(client._messages) == 1


class TestMessageBuilding:
    def test_submit_move_format(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        client.seat = "white"
        client.game_id = "room-1"
        client._sequence = 5

        # Can't actually send without a ws connection, but test the data shape
        import json

        action = {"action_type": "place", "component_type": "mark",
                  "to": {"zone": "board", "cell": "1,1"}}
        msg = {
            "message_type": "submit_move",
            "game_id": client.game_id,
            "player": client.seat,
            "sequence": client._sequence,
            "action": action,
        }
        serialized = json.dumps(msg)
        parsed = json.loads(serialized)
        assert parsed["message_type"] == "submit_move"
        assert parsed["player"] == "white"
        assert parsed["action"]["action_type"] == "place"


class TestRandomnessVerification:
    """The client checks the dice it was shown against the revealed seed.

    docs/design.md decision 8: the server commits to a randomness seed before any
    player acts and reveals it when the game finishes. A bot that keeps the
    rolls it was told about can then find out whether the server published a
    value it had not committed to.
    """

    seed = bytes([7]) * SEED_LEN

    def _client(self) -> BaizeClient:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="test")
        client._handle_message({
            "message_type": "welcome",
            "seat": "white",
            "game_id": "test-room",
            "randomness_commitment": seed_commitment(self.seed),
        })
        return client

    def _roll(self, draw: int, faces: int, count: int) -> dict:  # type: ignore[type-arg]
        return {
            "message_type": "random_result",
            "game_id": "test-room",
            "random_type": "roll",
            "random_value": [die(self.seed, draw, i, faces) for i in range(count)],
            "commitment": seed_commitment(self.seed),
            "draw": draw,
            "faces": faces,
        }

    def _reveal(self, draws: int) -> dict:  # type: ignore[type-arg]
        return {
            "message_type": "randomness_reveal",
            "game_id": "test-room",
            "commitment": seed_commitment(self.seed),
            "seed": self.seed.hex(),
            "draws": draws,
        }

    def test_welcome_records_the_commitment(self) -> None:
        client = self._client()
        assert client.randomness_commitment == seed_commitment(self.seed)

    def test_honest_rolls_raise_no_complaint(self) -> None:
        client = self._client()
        client._handle_message(self._roll(0, 6, 2))
        client._handle_message(self._roll(1, 20, 1))
        client._handle_message(self._reveal(2))

        assert client.randomness_complaints == []
        assert client.randomness_seed == self.seed.hex()

    def test_a_roll_the_seed_does_not_produce_is_caught(self) -> None:
        client = self._client()
        rigged = self._roll(0, 6, 2)
        rigged["random_value"] = [6, 6]
        client._handle_message(rigged)
        client._handle_message(self._reveal(1))

        assert len(client.randomness_complaints) == 1
        assert "draw 0 published [6, 6]" in client.randomness_complaints[0]

    def test_a_reveal_naming_another_commitment_is_caught(self) -> None:
        client = self._client()
        client._handle_message(self._roll(0, 6, 1))
        other = self._reveal(1)
        other["commitment"] = seed_commitment(bytes([8]) * SEED_LEN)
        client._handle_message(other)

        assert len(client.randomness_complaints) == 1
        assert "the welcome did not" in client.randomness_complaints[0]
        assert client.randomness_seed == "", "a disowned reveal is not recorded"

    def test_a_reveal_missing_its_seed_is_caught(self) -> None:
        client = self._client()
        client._handle_message({
            "message_type": "randomness_reveal",
            "game_id": "test-room",
            "commitment": seed_commitment(self.seed),
        })
        assert client.randomness_complaints == [
            "randomness_reveal missing 'seed' or 'commitment'"
        ]

    def test_fewer_draws_than_rolls_is_caught(self) -> None:
        client = self._client()
        client._handle_message(self._roll(0, 6, 1))
        client._handle_message(self._roll(1, 6, 1))
        client._handle_message(self._reveal(1))

        assert any("counts 1 draws" in c for c in client.randomness_complaints)

    def test_complaints_reach_on_error(self) -> None:
        client = self._client()
        errors: list[str] = []
        client.on_error = errors.append
        rigged = self._roll(0, 6, 1)
        rigged["random_value"] = [1 + (rigged["random_value"][0] % 6)]
        client._handle_message(rigged)
        client._handle_message(self._reveal(1))

        assert errors == client.randomness_complaints
        assert errors, "a rigged roll must be reported, not only recorded"

    def test_draws_and_shuffles_are_not_kept(self) -> None:
        # Neither can be checked from the broadcast alone: a draw takes cards
        # off a deck the seed already ordered, and a shuffle reorders hidden
        # state. Keeping them would mean complaining about the uncheckable.
        client = self._client()
        client._handle_message({
            "message_type": "random_result",
            "game_id": "test-room",
            "random_type": "draw",
            "random_value": ["card_1"],
            "commitment": seed_commitment(self.seed),
        })
        client._handle_message({
            "message_type": "random_result",
            "game_id": "test-room",
            "random_type": "shuffle",
            "random_value": None,
            "commitment": seed_commitment(self.seed),
            "draw": 0,
        })
        client._handle_message(self._reveal(1))

        assert client.randomness_complaints == []

    def test_a_malformed_roll_is_ignored_rather_than_trusted(self) -> None:
        client = self._client()
        bad = self._roll(0, 6, 1)
        bad["random_value"] = "not a list"
        client._handle_message(bad)
        client._handle_message(self._reveal(0))

        assert client.randomness_complaints == []
        assert client._rolls == []


class TestOwnMoveIsVisibleToTheMover:
    """The server answers a mover and the others differently.

    Everyone else gets a ``state_sync``; the player who moved gets a
    ``move_confirmed`` carrying ``result_state``, and nothing else. A client
    that read state only from ``state_sync`` therefore saw its own move appear
    one move late, and saw a game it had just won as still running -- found by
    playing tic-tac-toe through the container in scripts/smoke-test.sh, where
    the winner reported status "setup" after the winning move.
    """

    def _client(self) -> BaizeClient:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="r")
        client.seat = "X"
        client.game_id = "r"
        return client

    def _confirmation(self, sequence: int, status: str) -> dict[str, object]:
        return {
            "message_type": "move_confirmed",
            "game_id": "r",
            "sequence": sequence,
            "action": {"action_type": "place"},
            "result_state": {"status": status, "move_count": sequence, "turn": "O"},
        }

    def test_a_confirmation_updates_the_state(self) -> None:
        client = self._client()
        client._handle_message(self._confirmation(1, "playing"))

        assert client.state["status"] == "playing"
        assert client.state["move_count"] == 1

    def test_the_winner_sees_the_game_finish(self) -> None:
        client = self._client()
        client._handle_message(self._confirmation(5, "finished"))

        assert client.state["status"] == "finished"

    def test_a_confirmation_notifies_the_state_callback(self) -> None:
        client = self._client()
        seen: list[dict[str, object]] = []
        client.on_state = seen.append
        client._handle_message(self._confirmation(1, "playing"))

        assert len(seen) == 1
        assert seen[0]["status"] == "playing"

    def test_a_confirmation_without_a_state_leaves_the_state_alone(self) -> None:
        client = self._client()
        client.state = {"status": "playing"}
        message = self._confirmation(2, "finished")
        del message["result_state"]
        client._handle_message(message)

        assert client.state == {"status": "playing"}

    def test_a_confirmation_whose_state_is_not_a_dict_is_ignored(self) -> None:
        client = self._client()
        client.state = {"status": "playing"}
        message = self._confirmation(2, "finished")
        message["result_state"] = "finished"
        client._handle_message(message)

        assert client.state == {"status": "playing"}

    def test_the_sequence_still_advances(self) -> None:
        client = self._client()
        client._handle_message(self._confirmation(7, "playing"))

        assert client._sequence == 7


class TestReady:
    """Saying whether a seat is willing to start."""

    def test_ready_sends_the_seat_and_the_flag(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="r")
        client.seat = "X"
        client.game_id = "game-1"
        sent: list[str] = []
        client._ws = type("FakeWs", (), {"send": lambda _self, data: sent.append(data)})()

        client.ready()
        client.ready(False)

        assert [json.loads(message) for message in sent] == [
            {"message_type": "ready", "game_id": "game-1", "player": "X", "ready": True},
            {"message_type": "ready", "game_id": "game-1", "player": "X", "ready": False},
        ]

    def test_ready_without_a_connection_is_an_error_not_a_silence(self) -> None:
        client = BaizeClient(server_url="ws://localhost:8080", room_id="r")
        with pytest.raises(RuntimeError, match="not connected"):
            client.ready()
