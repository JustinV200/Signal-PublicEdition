// The names of the rooms that marked agents were given text from. The mark carries only the
// room's id, so the rooms list is read to name it: only when asked (`want`), one read at a time
// and at most one a minute. Any failure reads as `unknown`, never as a room that's gone.
import type { RoomsListing } from "../../api/rooms";

export type RoomLookup =
  | { state: "found"; name: string }
  | { state: "gone" }
  | { state: "unknown" }
  | { state: "reading" };

export interface RoomNames {
  subscribe(listener: () => void): () => void;
  /** The same object until a read ends, as useSyncExternalStore needs. */
  snapshot(room: string): RoomLookup;
  /** A marked agent with this room is on screen: read the list if it's due. */
  want(): void;
}

const READ_EVERY_MS = 60_000;

/** What the last read says about `room`; `listing` is null when there is no good one. */
function lookUp(listing: RoomsListing | null, hasFailed: boolean, room: string): RoomLookup {
  if (!listing) return { state: hasFailed ? "unknown" : "reading" };
  const found = listing.rooms.find((row) => row.id === room);
  if (found) return { state: "found", name: found.name };
  const dm = listing.dms.find((row) => row.id === room || row.older.includes(room));
  if (dm) return { state: "found", name: dm.person.name ?? dm.person.keyShort };
  return { state: listing.unchecked.length === 0 ? "gone" : "unknown" };
}

/**
 * @param read Reads the rooms list; it may reject.
 * @param now Epoch ms.
 */
export function createRoomNames(deps: {
  read: () => Promise<RoomsListing>;
  now: () => number;
}): RoomNames {
  let listing: RoomsListing | null = null;
  let hasFailed = false;
  let isReading = false;
  let readAt: number | null = null;
  const looked = new Map<string, RoomLookup>();
  const listeners = new Set<() => void>();

  const settle = (next: RoomsListing | null) => {
    listing = next;
    hasFailed = next === null;
    isReading = false;
    looked.clear();
    for (const listener of listeners) listener();
  };

  return {
    subscribe(listener) {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    snapshot(room) {
      const known = looked.get(room) ?? lookUp(listing, hasFailed, room);
      looked.set(room, known);
      return known;
    },
    want() {
      if (isReading || (readAt !== null && deps.now() - readAt < READ_EVERY_MS)) return;
      isReading = true;
      readAt = deps.now();
      // Deliberately silent: the mark is what matters, and it's already drawn.
      deps.read().then(settle, () => settle(null));
    },
  };
}
