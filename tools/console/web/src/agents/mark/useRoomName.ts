// One room's name for a marked agent on screen, from the page's one RoomNames store. It never
// shows an error and never signs the page out: a failed read (the phone door has no such route)
// is `unknown`.
import { useEffect, useSyncExternalStore } from "react";
import { getRooms } from "../../api/rooms";
import { useTicker } from "../../time";
import { createRoomNames } from "./roomNames";
import type { RoomLookup } from "./roomNames";

/** How often a shown name asks whether a read is due. */
const ASK_EVERY_MS = 15_000;

const names = createRoomNames({ read: getRooms, now: () => Date.now() });

/** What is known about `room`, read again about once a minute while shown. */
export function useRoomName(room: string): RoomLookup {
  const tick = useTicker(ASK_EVERY_MS);
  useEffect(() => names.want(), [room, tick]);
  const snapshot = () => names.snapshot(room);
  return useSyncExternalStore(names.subscribe, snapshot, snapshot);
}
