#!/usr/bin/env bash
# Build the container, start it, and play a real game through it.
#
# This is the test that the pieces fit: the engine, the server, the web client
# and the catalogue are each covered by their own suites, and none of those
# would notice that the image ships without games/, that the web client was
# never built into it, or that the port it listens on is not the one it
# publishes. A game played to a win through the published port notices all
# three.
#
# Usage: scripts/smoke-test.sh [--keep]
#   --keep  leave the container running afterwards, to poke at it
#
# CONTAINER=podman uses podman instead of docker. With neither set, docker is
# used if its daemon answers and podman otherwise, because a rootless podman is
# often the only one a developer has.
#
# SKIP_BUILD=1 tests an image that is already built, which is what CI wants:
# the workflow builds once with its own cache and would otherwise build again
# here, uncached.
set -euo pipefail

cd "$(dirname "$0")/.."

IMAGE=${IMAGE:-baize:smoke}
PORT=${PORT:-18080}
NAME=${NAME:-baize-smoke}
KEEP=0
[[ ${1:-} == --keep ]] && KEEP=1

if [[ -z ${CONTAINER:-} ]]; then
  if docker info >/dev/null 2>&1; then CONTAINER=docker
  elif podman info >/dev/null 2>&1; then CONTAINER=podman
  else echo "no usable docker or podman" >&2; exit 1
  fi
fi
echo "==> using $CONTAINER"

cleanup() {
  local code=$?
  if (( KEEP )); then
    echo "==> leaving $NAME running on port $PORT"
  else
    if (( code != 0 )); then
      echo "==> container log:" >&2
      $CONTAINER logs "$NAME" 2>&1 | tail -30 >&2 || true
    fi
    $CONTAINER rm -f "$NAME" >/dev/null 2>&1 || true
  fi
  exit $code
}
trap cleanup EXIT

if [[ ${SKIP_BUILD:-0} == 1 ]]; then
  echo "==> using the existing $IMAGE"
else
  echo "==> building $IMAGE"
  $CONTAINER build -t "$IMAGE" .
fi

echo "==> starting $NAME on :$PORT"
$CONTAINER rm -f "$NAME" >/dev/null 2>&1 || true
$CONTAINER run -d --name "$NAME" -p "127.0.0.1:$PORT:8080" "$IMAGE" >/dev/null

BASE="http://127.0.0.1:$PORT"

echo -n "==> waiting for health"
for _ in $(seq 60); do
  if [[ $(curl -fsS "$BASE/health" 2>/dev/null || true) == ok ]]; then
    echo " ok"
    break
  fi
  # A container that has already exited will never answer; say so at once
  # rather than spending a minute finding out.
  if [[ $($CONTAINER inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null) != true ]]; then
    echo; echo "container exited before it was ready" >&2; exit 1
  fi
  echo -n .
  sleep 1
done
[[ $(curl -fsS "$BASE/health") == ok ]] || { echo; echo "never became healthy" >&2; exit 1; }

check() {  # check <description> <command...>
  local what=$1; shift
  if "$@" >/dev/null; then
    echo "    ok: $what"
  else
    echo "    FAILED: $what" >&2
    exit 1
  fi
}

echo "==> the catalogue is in the image"
GAMES=$(curl -fsS "$BASE/games" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')
echo "    $GAMES games"
[[ $GAMES -ge 64 ]] || { echo "    FAILED: expected at least 64 games, got $GAMES" >&2; exit 1; }
check "a definition can be fetched" \
  bash -c "curl -fsS '$BASE/games/tic-tac-toe.json' | python3 -c 'import json,sys; json.load(sys.stdin)'"

echo "==> the web client is in the image"
check "/ serves the lobby" \
  bash -c "curl -fsS '$BASE/' | grep -q '<title>Baize</title>'"
check "/app.js serves the bundle" \
  bash -c "[[ \$(curl -fsS -o /dev/null -w '%{size_download}' '$BASE/app.js') -gt 10000 ]]"
check "/app.css serves the stylesheet" \
  bash -c "curl -fsS '$BASE/app.css' | grep -q felt"

echo "==> playing a game"
python3 scripts/smoke_game.py "$BASE"

echo "==> all good"
