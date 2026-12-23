// The two reads the room event's selects offer: the rooms (`GET /api/rooms`) and the picked
// room's members, each read once per key, and a failed read in words.
import { useEffect, useState } from "react";
import { getRoom, getRooms } from "../../../../../../api/rooms";
import type { Member, RoomRow } from "../../../../../../api/rooms";
import { readErrorOf } from "../../../../../../rooms";

/** One read: not asked for, on its way, its data, or why there is none. */
export type ReadOf<T> =
  | { status: "idle" | "reading" }
  | { status: "ready"; data: T }
  | { status: "failed"; words: string; retry: () => void };

export interface RoomReads {
  rooms: ReadOf<RoomRow[]>;
  members: ReadOf<Member[]>;
}

const LIST_KEY = "rooms";
const NO_ROUTE_WORDS = "this console can't list rooms yet";

/** A failed read in words, without a final full stop. */
export function failureWords(error: unknown): string {
  const { error: words, fix } = readErrorOf(error);
  // A console without the route answers with no JSON, so only the status is left to read.
  if (words.endsWith("HTTP 404")) return NO_ROUTE_WORDS;
  return [words, fix]
    .map((part) => part.replace(/\.$/, ""))
    .filter(Boolean)
    .join(". ");
}

const readRooms = async () => (await getRooms()).rooms;

/** @throws Error with the server's words when the room's members can't be read. */
async function readMembers(roomId: string): Promise<Member[]> {
  const { members } = await getRoom(roomId, ["members"]);
  if (!members.ok) {
    throw new Error([members.error.error, members.error.fix].filter(Boolean).join(" "));
  }
  return members.data.members;
}

/**
 * Reads `key` once (null: nothing to read); a failed read can be asked again with its `retry`.
 * An answer for a key left behind is dropped.
 */
function useRead<T>(key: string | null, read: (key: string) => Promise<T>): ReadOf<T> {
  const [held, setHeld] = useState<{ key: string; result: ReadOf<T> } | null>(null);
  const isHeld = held !== null && held.key === key;
  useEffect(() => {
    if (key === null || isHeld) return;
    let isCurrent = true;
    const keep = (result: ReadOf<T>) => isCurrent && setHeld({ key, result });
    read(key).then(
      (data) => keep({ status: "ready", data }),
      (error: unknown) =>
        // Forgetting the answer makes the effect read again.
        keep({ status: "failed", words: failureWords(error), retry: () => setHeld(null) }),
    );
    return () => {
      isCurrent = false;
    };
  }, [key, isHeld, read]);
  if (key === null) return { status: "idle" };
  return isHeld ? held.result : { status: "reading" };
}

/** The rooms, once the room event is shown, and the members of the picked room while it is in that list. */
export function useRoomReads(isWanted: boolean, roomId: string): RoomReads {
  const rooms = useRead(isWanted ? LIST_KEY : null, readRooms);
  const isListed =
    isWanted && rooms.status === "ready" && rooms.data.some((room) => room.id === roomId);
  const members = useRead(isListed ? roomId : null, readMembers);
  // The picked room's members can't be asked for yet, but they are on their way.
  const isWaitingOnList = roomId !== "" && rooms.status === "reading";
  return { rooms, members: isWaitingOnList ? { status: "reading" } : members };
}
