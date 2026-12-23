// The live `room.*` events on GET /api/events (rooms contract part 7). Snapshots replace the
// last one; nothing is replayed after a reconnect.
import type { Iso, NamedKey, ThreadName } from "./common";
import type { Unread } from "./list";
import type { RoomMessage, SeenRow, WorkingAsk } from "./thread";

export type RoomChangedPart =
  | "list"
  | "head"
  | "members"
  | "codes"
  | "files"
  | "agent"
  | "skills"
  | "settings"
  | "code"
  | "shares"
  | "thread";

export type RoomNoticeKind =
  | "message"
  | "mention"
  | "join_request"
  | "kick"
  | "warning"
  | "overlap"
  | "conflict"
  | "file_shared"
  | "share_waiting";

/** For desktop notifications (U46): one new feed event. All text is untrusted. */
export interface RoomNotice {
  id: string;
  room: string;
  roomName: string;
  kind: RoomNoticeKind;
  who: string | null;
  /** The short key of `who` (`7F3A 91C2`); "" when not known. */
  whoKey: string;
  /** message, mention, overlap: the thread it is in; null when the kind has none. */
  thread: "chat" | "agent" | null;
  at: Iso;
  /** At most 80 characters, one line; "" when the kind has none. */
  text: string;
  /** overlap, conflict: the shared paths, at most 5. */
  paths: string[];
  /** There are more shared paths than `paths` holds: the words then end `and more`. */
  morePaths: boolean;
  /**
   * conflict: whether it is with main. With `who` null, false is someone who can't be looked
   * up any more, and null is `someone or main`. Null on every other kind.
   */
  withMain: boolean | null;
  /** The notice is about you, e.g. your removal; null when not said. */
  isMe: boolean | null;
}

export type RoomEvent =
  | { type: "room.chat"; data: { id: string; room: string; message: RoomMessage } }
  | { type: "room.agent"; data: { id: string; room: string; message: RoomMessage } }
  | { type: "room.typing"; data: { id: string; room: string; people: NamedKey[] } }
  | {
      type: "room.receipt";
      data: { id: string; room: string; thread: ThreadName; seen: SeenRow[] };
    }
  | {
      type: "room.presence";
      data: {
        id: string;
        room: string;
        members: { key: string; online: boolean; lastSeen: Iso | null }[];
      };
    }
  | { type: "room.working"; data: { id: string; room: string; asks: WorkingAsk[] } }
  | {
      type: "room.changed";
      data: { id: string; room: string | null; parts: RoomChangedPart[] };
    }
  | { type: "room.unread"; data: { id: string; room: string; unread: Unread } }
  | { type: "room.notice"; data: RoomNotice };
