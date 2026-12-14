/**
 * The parts of the app that are just decisions, with no document to touch.
 *
 * Separate from app.ts because that module registers the custom elements and
 * reads the page as soon as it is imported, which a test runner outside a
 * browser cannot do. Everything here is a pure function of its arguments, so
 * the choices the app makes -- which seat to take, what a player count reads
 * as, where the server is -- can be checked without a DOM.
 */

/** One seat of a room, as GET /rooms/{id} reports it. */
export interface SeatSummary {
  seat: string;
  connected: boolean;
  ready: boolean;
}

/** A room, as GET /rooms/{id} reports it. */
export interface RoomDetail {
  room_id: string;
  game_name: string;
  max_players: number;
  seats: SeatSummary[];
  room_phase: string;
  created_at: number;
  randomness_commitment: string;
}

/** One catalogue entry, as GET /games reports it. */
export interface CatalogueEntry {
  name: string;
  file: string;
  players: unknown;
}

/**
 * Where the API is: the page's own origin unless `?server=` says otherwise.
 *
 * Same-origin is the normal case, because one binary serves both the page and
 * the API. The override is for a page opened from a file or a dev server
 * while the API runs elsewhere.
 */
export function apiBase(origin: string, search: string): string {
  const override = new URLSearchParams(search).get("server");
  return (override ?? origin).replace(/\/$/, "");
}

/** The WebSocket URL for a room, derived from an API base. */
export function socketUrl(base: string, room: string): string {
  return `${base.replace(/^http/, "ws")}/ws/${encodeURIComponent(room)}`;
}

/** The room id in `/game/{room_id}`, or in `?room=`, or nothing. */
export function roomIdFrom(pathname: string, search: string): string | null {
  const fromPath = /^\/game\/([^/]+)\/?$/.exec(pathname);
  if (fromPath?.[1]) return decodeURIComponent(fromPath[1]);
  return new URLSearchParams(search).get("room");
}

/**
 * Choose which seat to take: the one asked for, else the first free one.
 *
 * Nothing reserves it. Two people opening the same link at the same moment
 * both pick the same free seat and the second is refused by the server, which
 * is the right place for that answer to come from -- a page cannot hold a
 * seat for someone who has not connected yet. A seat named in the link that
 * is already taken falls back to a free one rather than failing, because the
 * common way to reach a taken seat is to reopen your own link after the
 * browser dropped the socket.
 *
 * ponytail: first-free, so a reload after a disconnect can land on a
 * different seat than before. Upgrade path is a seat token in the join link,
 * which needs the server to remember who held what.
 */
export function chooseSeat(room: RoomDetail, asked: string | null): string | null {
  if (asked) {
    const wanted = room.seats.find((seat) => seat.seat === asked);
    if (wanted && !wanted.connected) return wanted.seat;
  }
  return room.seats.find((seat) => !seat.connected)?.seat ?? null;
}

/** Describe a game's player count for the catalogue list. */
export function playerCount(players: unknown): string {
  if (Array.isArray(players)) return `${players.length} players`;
  if (players && typeof players === "object") {
    const range = players as { min?: number; max?: number };
    if (typeof range.min !== "number" || typeof range.max !== "number") return "";
    if (range.min === range.max) return `${range.min} players`;
    return `${range.min}–${range.max} players`;
  }
  return "";
}
