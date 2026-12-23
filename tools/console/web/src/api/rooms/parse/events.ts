// The `room.*` events (contract part 7). An unknown name or a malformed payload is null.
import { isDict } from "../../parseFields";
import type { Dict } from "../../parseFields";
import type { RoomChangedPart, RoomEvent, RoomNotice, RoomNoticeKind } from "../types";
import { namedKeys } from "./common";
import { flag, flagOrNull, known, maybe, oneOf, rows, strings, text, textOrNull } from "./fields";
import { unread } from "./list";
import { message, seenRow, workingAsk } from "./thread";

const PARTS: readonly RoomChangedPart[] = [
  "list",
  "head",
  "members",
  "codes",
  "files",
  "agent",
  "skills",
  "settings",
  "code",
  "shares",
  "thread",
];
const NOTICE_KINDS: readonly RoomNoticeKind[] = [
  "message",
  "mention",
  "join_request",
  "kick",
  "warning",
  "overlap",
  "conflict",
  "file_shared",
  "share_waiting",
];

function notice(data: Dict, id: string, room: string): RoomNotice | null {
  const kind = oneOf(data.kind, NOTICE_KINDS, null);
  if (!kind) return null;
  return {
    id,
    room,
    kind,
    roomName: text(data.roomName),
    who: textOrNull(data.who),
    whoKey: text(data.whoKey),
    thread: oneOf(data.thread, ["chat", "agent"], null),
    at: text(data.at),
    text: text(data.text),
    paths: strings(data.paths),
    // Unreadable flags never claim more than we know: the list may be cut, main or not is open.
    morePaths: data.morePaths !== false,
    withMain: flagOrNull(data.withMain),
    isMe: flagOrNull(data.isMe),
  };
}

// The events whose data names a room.
function roomEvent(name: string, data: Dict, id: string, room: string): RoomEvent | null {
  const base = { id, room };
  switch (name) {
    case "room.chat":
    case "room.agent": {
      const said = maybe(data.message, message);
      return said && { type: name, data: { ...base, message: said } };
    }
    case "room.typing":
      return Array.isArray(data.people)
        ? { type: name, data: { ...base, people: namedKeys(data.people) } }
        : null;
    case "room.receipt": {
      // A snapshot replaces that thread's seen lines, so a guessed thread would wipe another's.
      const thread = oneOf(data.thread, ["chat", "agent"], null);
      return thread && Array.isArray(data.seen)
        ? { type: name, data: { ...base, thread, seen: rows(data.seen, seenRow) } }
        : null;
    }
    case "room.presence": {
      if (!Array.isArray(data.members)) return null;
      const members = rows(data.members, (row) =>
        text(row.key)
          ? { key: text(row.key), online: flag(row.online), lastSeen: textOrNull(row.lastSeen) }
          : null,
      );
      return { type: name, data: { ...base, members } };
    }
    case "room.working":
      return Array.isArray(data.asks)
        ? { type: name, data: { ...base, asks: rows(data.asks, workingAsk) } }
        : null;
    case "room.unread": {
      const counts = maybe(data.unread, unread);
      return counts && { type: name, data: { ...base, unread: counts } };
    }
    case "room.notice": {
      const found = notice(data, id, room);
      return found && { type: name, data: found };
    }
    default:
      return null;
  }
}

/** One event by name from its decoded JSON. */
export function parseRoomEvent(name: string, value: unknown): RoomEvent | null {
  if (!isDict(value)) return null;
  const id = text(value.id);
  if (!id) return null;
  const room = textOrNull(value.room);
  if (name === "room.changed") {
    if (!Array.isArray(value.parts) || (value.room !== null && !room)) return null;
    return { type: name, data: { id, room, parts: known(value.parts, PARTS) } };
  }
  return room ? roomEvent(name, value, id, room) : null;
}
