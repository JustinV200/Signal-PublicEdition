// The room mark and the "needs you" flag on a tree node (rooms contract, Amendments 40 to 44):
// whether an agent has been given text from a room, parsed so that nothing but an explicit null
// ever reads as unmarked. parse.ts puts both on AgentNode.
import { isDict } from "../parseFields";
import type { Dict } from "../parseFields";

export type RoomMark =
  | { state: "unmarked" }
  | {
      state: "marked";
      /** `agent`: another marked agent passed it on (`via`). */
      cause: "room_text" | "agent";
      /** The room's 64-hex id; null when the daemon doesn't know which. */
      room: string | null;
      via: string | null;
      /** The daemon's local time, as sent. */
      at: string | null;
    }
  /** The daemon can't tell what the conversation has read. */
  | { state: "unknown_history"; at: string | null }
  /** The daemon didn't say clearly: treated as marked. */
  | { state: "unsure" };

const ROOM_ID = /^[0-9a-f]{64}$/;
/** The console's AGENT_ID_PATTERN (server/routes/controls/agents.py). */
const AGENT_ID = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const MAX_MARK_TIME = 40;
const MAX_FLAG_TIME = 64;

const isShortText = (value: unknown, max: number): value is string =>
  typeof value === "string" && value.length > 0 && value.length <= max;

const fitting = (value: unknown, pattern: RegExp): string | null =>
  typeof value === "string" && pattern.test(value) ? value : null;

/** `node` is the raw tree node: a missing key and a null value mean different things. */
export function parseRoomMark(node: Dict): RoomMark {
  if (!Object.hasOwn(node, "room_mark")) return { state: "unsure" };
  const raw = node.room_mark;
  if (raw === null) return { state: "unmarked" };
  if (!isDict(raw)) return { state: "unsure" };
  const at = isShortText(raw.at, MAX_MARK_TIME) ? raw.at : null;
  const cause = raw.cause;
  if (cause === "unknown_history") return { state: "unknown_history", at };
  if (cause !== "room_text" && cause !== "agent") return { state: "unsure" };
  const room = fitting(raw.room, ROOM_ID);
  return { state: "marked", cause, room, via: fitting(raw.via, AGENT_ID), at };
}

/**
 * The raise's time exactly as sent; "" when the flag is set but its value makes no sense; null
 * when not set. A missing key is an older daemon with no such flag, so there is nothing to show.
 */
export function parseNeedsOwnerAt(node: Dict): string | null {
  const raw = node.needs_owner_at;
  if (raw === undefined || raw === null) return null;
  return isShortText(raw, MAX_FLAG_TIME) ? raw : "";
}

/** Marked, or "unsure". False for unmarked and for unknown_history, which the daemon doesn't hold back either. */
export function mayHoldRoomText(mark: RoomMark): boolean {
  return mark.state === "marked" || mark.state === "unsure";
}
