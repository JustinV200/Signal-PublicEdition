// The room list's order and groups (spec 4). Pure.
import type { RoomRow } from "../../api/rooms";

/** Newest activity first, rooms with none last, then by name. */
export function sortRooms(rooms: readonly RoomRow[]): RoomRow[] {
  // ISO UTC text sorts by time; "" (no activity) sorts last.
  return [...rooms].sort(
    (a, b) =>
      (b.lastActivity ?? "").localeCompare(a.lastActivity ?? "") || a.name.localeCompare(b.name),
  );
}

/** The rows a list of ids names, in the ids' order. */
export function inOrder<T extends { id: string }>(ids: readonly string[], rows: readonly T[]): T[] {
  const byId = new Map(rows.map((row) => [row.id, row]));
  return ids.flatMap((id) => byId.get(id) ?? []);
}

/** The room `delta` rows from the open one, without wrapping; null at an end. */
export function stepRoom(
  ids: readonly string[],
  openId: string | null,
  delta: 1 | -1,
): string | null {
  const at = openId === null ? -1 : ids.indexOf(openId);
  return ids[at + delta] ?? null;
}
