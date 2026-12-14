/**
 * Glue that turns the Baize custom elements into a usable two-page app.
 *
 * One module serves both pages and branches on which root element the
 * document has, because the two screens share everything that is awkward --
 * where the server is, how a seat is chosen, how an error is shown -- and
 * differ only in what they render. Two bundles would duplicate all of it.
 *
 * Everything is served by the game server itself, so the API is same-origin
 * and there is nothing to configure: a URL is enough to play. `?server=` is
 * honoured anyway, for a page opened from a file or a dev server while the
 * API runs somewhere else.
 */

import "./index.js";
import {
  type CatalogueEntry,
  type RoomDetail,
  apiBase as resolveApiBase,
  chooseSeat,
  playerCount,
  roomIdFrom,
  socketUrl as resolveSocketUrl,
} from "./app-lib.js";

/** Where the API is, for this page. */
function apiBase(): string {
  return resolveApiBase(location.origin, location.search);
}

/** The WebSocket URL for a room. */
function socketUrl(room: string): string {
  return resolveSocketUrl(apiBase(), room);
}

/** Fetch JSON, raising the server's own error message when it sends one. */
async function getJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiBase() + path, init);
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      body && typeof body === "object" && "error" in body
        ? String((body as { error: unknown }).error)
        : `${response.status} ${response.statusText}`;
    throw new Error(message);
  }
  return body as T;
}

/** Put a message in the page's status line. */
function status(text: string, kind: "info" | "error" = "info"): void {
  const el = document.getElementById("status");
  if (el) {
    el.textContent = text;
    el.className = kind;
  }
}

// ---------------------------------------------------------------- the lobby

/** Build the lobby: the catalogue to start from and the rooms already open. */
async function startLobby(root: HTMLElement): Promise<void> {
  const picker = root.querySelector<HTMLSelectElement>("#game");
  const create = root.querySelector<HTMLButtonElement>("#create");
  const open = root.querySelector<HTMLElement>("#open-rooms");
  if (!picker || !create || !open) return;

  status("Loading the catalogue…");
  let catalogue: CatalogueEntry[];
  try {
    catalogue = await getJson<CatalogueEntry[]>("/games");
  } catch (error) {
    status(`Cannot reach the server: ${(error as Error).message}`, "error");
    return;
  }
  catalogue.sort((a, b) => a.name.localeCompare(b.name));
  for (const game of catalogue) {
    const option = document.createElement("option");
    option.value = game.file;
    option.textContent = `${game.name} — ${playerCount(game.players)}`;
    picker.append(option);
  }
  // Tic-tac-toe is the one game that needs no explaining, so it opens
  // selected: the first thing a visitor can do is press one button and play.
  const first = catalogue.findIndex((g) => g.file === "tic-tac-toe.json");
  if (first >= 0) picker.selectedIndex = first;
  status(`${catalogue.length} games.`);
  create.disabled = false;

  create.addEventListener("click", () => {
    void (async () => {
      create.disabled = true;
      status("Creating a table…");
      try {
        const definition = await getJson<unknown>(`/games/${picker.value}`);
        const room = await getJson<{ room_id: string }>("/rooms", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ definition }),
        });
        location.href = `/game/${encodeURIComponent(room.room_id)}`;
      } catch (error) {
        status(`Could not create a table: ${(error as Error).message}`, "error");
        create.disabled = false;
      }
    })();
  });

  await refreshOpenRooms(open);
}

/** List the rooms anyone can join, or say that there are none. */
async function refreshOpenRooms(open: HTMLElement): Promise<void> {
  type Summary = {
    room_id: string;
    game_name: string;
    players_connected: number;
    max_players: number;
  };
  let rooms: Summary[];
  try {
    rooms = await getJson<Summary[]>("/rooms");
  } catch {
    return; // The catalogue is the page's job; an empty room list is not fatal.
  }
  open.replaceChildren();
  if (rooms.length === 0) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "No tables open yet.";
    open.append(empty);
    return;
  }
  for (const room of rooms) {
    const link = document.createElement("a");
    link.href = `/game/${encodeURIComponent(room.room_id)}`;
    link.textContent = `${room.game_name} — ${room.players_connected}/${room.max_players} seated`;
    const item = document.createElement("div");
    item.className = "room";
    item.append(link);
    open.append(item);
  }
}

// ------------------------------------------------------------ the game page

/** Build the game page for whatever room the URL names. */
async function startGame(root: HTMLElement): Promise<void> {
  const roomId = roomIdFrom(location.pathname, location.search);
  if (!roomId) {
    status("This link names no room. Start a table from the lobby.", "error");
    return;
  }

  let room: RoomDetail;
  try {
    room = await getJson<RoomDetail>(`/rooms/${encodeURIComponent(roomId)}`);
  } catch (error) {
    status(`Cannot open this table: ${(error as Error).message}`, "error");
    return;
  }

  const seat = chooseSeat(room, new URLSearchParams(location.search).get("seat"));
  if (!seat) {
    status(`Every seat at this ${room.game_name} table is taken.`, "error");
    return;
  }

  const title = document.getElementById("game-name");
  if (title) title.textContent = room.game_name;
  document.title = `${room.game_name} — Baize`;
  renderSeats(room, seat);
  renderShareLinks(room, seat);
  renderCommitment(room);

  const game = document.createElement("baize-game");
  game.setAttribute("src", `${apiBase()}/rooms/${encodeURIComponent(roomId)}/definition`);
  game.setAttribute("server", socketUrl(roomId));
  game.setAttribute("player", seat);
  game.append(
    document.createElement("baize-board"),
    document.createElement("baize-hand"),
    document.createElement("baize-score"),
  );

  game.addEventListener("baize-connection", (event) => {
    const detail = (event as CustomEvent<{ status?: string }>).detail;
    if (detail?.status === "connected") status(`Seated as ${seat}.`);
    else if (detail?.status === "disconnected") status("Disconnected — reconnecting…", "error");
  });
  game.addEventListener("baize-move-rejected", (event) => {
    const detail = (event as CustomEvent<{ reason?: string }>).detail;
    status(`Move rejected: ${detail?.reason ?? "no reason given"}`, "error");
  });

  root.replaceChildren(game);
  status(`Seated as ${seat}. Connecting…`);
}

/** Show who is at the table and which seat is this browser's. */
function renderSeats(room: RoomDetail, mine: string): void {
  const el = document.getElementById("seats");
  if (!el) return;
  el.replaceChildren();
  for (const seat of room.seats) {
    const chip = document.createElement("span");
    chip.className = "seat";
    if (seat.seat === mine) chip.classList.add("mine");
    if (seat.connected) chip.classList.add("connected");
    chip.textContent = seat.seat === mine ? `${seat.seat} (you)` : seat.seat;
    el.append(chip);
  }
}

/** A link per empty seat, to send to whoever is taking it. */
function renderShareLinks(room: RoomDetail, mine: string): void {
  const el = document.getElementById("invite");
  if (!el) return;
  const free = room.seats.filter((s) => s.seat !== mine && !s.connected);
  el.replaceChildren();
  if (free.length === 0) return;
  const label = document.createElement("p");
  label.className = "muted";
  label.textContent = free.length === 1 ? "Send this link:" : "Send one link each:";
  el.append(label);
  for (const seat of free) {
    const url = new URL(location.href);
    url.searchParams.set("seat", seat.seat);
    const link = document.createElement("a");
    link.href = url.href;
    link.textContent = `${seat.seat}: ${url.href}`;
    link.className = "invite-link";
    el.append(link);
  }
}

/**
 * Show the room's randomness commitment.
 *
 * It is there before anyone sits down, which is the whole point of it: the
 * server fixed its dice before it knew who was playing, and after the game
 * ends it sends the seed, which the client checks against every roll it saw.
 * See docs/design.md decision 8.
 */
function renderCommitment(room: RoomDetail): void {
  const el = document.getElementById("commitment");
  if (!el || !room.randomness_commitment) return;
  el.textContent = `dice committed: ${room.randomness_commitment.slice(0, 16)}…`;
  el.title = room.randomness_commitment;
}

// ------------------------------------------------------------------- wiring

const lobby = document.getElementById("lobby");
const table = document.getElementById("table");
if (lobby) void startLobby(lobby);
if (table) void startGame(table);
