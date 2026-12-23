// What an empty chat says. An empty thread is only what this PC holds, so it claims `no
// messages` only when this PC can be expected to hold them all. Part of rooms/chat.
import type { RoomHead } from "../../api/rooms";
import { EmptyState } from "../../empty";
import { liveFacts, writeBlock } from "../words/standingWords";

/** Whether older messages may still be on their way, or couldn't be checked for. */
function mayBeBehind(room: RoomHead): boolean {
  return (
    room.syncing ||
    !room.lastSynced ||
    room.unchecked.includes("syncing") ||
    room.unchecked.includes("lastSynced") ||
    !liveFacts(room.standing.state).presence
  );
}

function words(room: RoomHead): { label: string; line: string } {
  if (writeBlock(room.standing) || (room.dm && room.dm.state !== "open")) {
    return {
      label: "No messages here",
      line: "Nothing was written here, or it never reached this PC.",
    };
  }
  // An open direct message has no sync of its own to be behind on.
  if (!room.dm && mayBeBehind(room)) {
    return { label: "No messages here yet", line: "Older messages may not have reached this PC." };
  }
  const who = room.kind === "dm" ? "Only the two of you see" : "Everyone in the room sees";
  return { label: "No messages yet", line: `Say hello. ${who} what you write here.` };
}

/** The empty state of `room`'s chat. */
export function ChatEmpty({ room }: { room: RoomHead }) {
  const { label, line } = words(room);
  return <EmptyState label={label}>{line}</EmptyState>;
}
