// The hooks on the one room store (roomReads.ts). A 401 seen by the store signs the page out.
import { useCallback, useEffect, useSyncExternalStore } from "react";
import { getRoom, subscribeRoomEvents, subscribeRoomResync } from "../../api/rooms";
import type { RoomHead, WorkingAsk } from "../../api/rooms";
import { useStore } from "../../state";
import { createRoomReads, NOTHING_READ } from "./roomReads";
import type { PartData, PartName, PartView, RoomSnapshot } from "./roomReads";

/** A read that never answers would block every later one, `Check again` included. */
const READ_LIMIT_MS = 30_000;

const reads = createRoomReads({
  getRoom: (room, parts) => getRoom(room, parts, AbortSignal.timeout(READ_LIMIT_MS)),
  onEvent: subscribeRoomEvents,
  onResync: subscribeRoomResync,
});

/** One value out of a room's snapshot; `part` undefined subscribes to nothing. */
function useRoomValue<T>(
  room: string | null,
  part: PartName | null | undefined,
  select: (snapshot: RoomSnapshot) => T,
): T {
  // Stable per (room, part): a new subscribe function would resubscribe, and read, each render.
  const subscribe = useCallback(
    (listener: () => void) =>
      room === null || part === undefined ? () => {} : reads.subscribe(room, part, listener),
    [room, part],
  );
  const read = () => select(reads.snapshot(room ?? ""));
  const value = useSyncExternalStore(subscribe, read, read);
  const isSignedOut = useSyncExternalStore(
    subscribe,
    () => reads.snapshot(room ?? "").isSignedOut,
    () => false,
  );
  const { dispatch } = useStore();
  // A hook that reads nothing must not sign out: it may run before the one that clears an old flag.
  const isSubscribed = room !== null && part !== undefined;
  useEffect(() => {
    // Read again here: subscribing (an earlier effect) clears a flag left from before a new
    // sign-in, and the rendered value would sign the page straight out again.
    if (isSubscribed && isSignedOut && reads.snapshot(room ?? "").isSignedOut) {
      dispatch({ type: "auth", auth: "out" });
    }
  }, [isSubscribed, isSignedOut, room, dispatch]);
  return value;
}

/** The room's head; nothing for a null room. */
export function useRoomHead(room: string | null): PartView<RoomHead> {
  return useRoomValue(room, null, (snapshot) => snapshot.head);
}

/** One detail part; nothing (and no read) for a null part. */
export function useRoomPart<P extends PartName>(
  room: string,
  part: P | null,
): PartView<PartData<P>> {
  return useRoomValue(
    room,
    part ?? undefined,
    (snapshot) => (part && snapshot.parts[part]) || NOTHING_READ,
  ) as PartView<PartData<P>>;
}

/** The asks running in the room now. */
export function useRoomWorking(room: string): readonly WorkingAsk[] {
  return useRoomValue(room, "agent", (snapshot) => snapshot.working);
}

/** Reads again now, after a write. No parts: the head and every part on screen. */
export function refreshRoom(room: string, parts?: readonly PartName[]): void {
  reads.refresh(room, parts);
}
