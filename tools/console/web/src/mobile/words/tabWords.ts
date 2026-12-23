// The short status words under each phone tab: Chat's `2 new`, Tasks'
// `2 need you`, Voice's `running` or `stopped`, Rooms' `2 new` or `1 to vote`.
// Words carry the count, so nothing leans on a coloured badge.
import { chatNewCount } from "../../state";
import type { AppState } from "../../state";
import { needsYouWords, newWords } from "../../status";
import type { MobileTab } from "../nav";

/** What the tab words are made from. */
export interface TabCounts {
  /** Chat rows not seen yet. */
  chatNew: number;
  /** Tasks waiting on the owner. */
  needsYou: number;
  /** Voice runs on the PC; null before the first snapshot. */
  voiceRunning: boolean | null;
  /** The last read of the rooms list; null before one. */
  rooms: RoomCounts | null;
}

export interface RoomCounts {
  /** Null when it couldn't be checked. */
  unread: number | null;
  /** Null when it couldn't be checked. */
  toVote: number | null;
  /** The last read failed, so the counts are old. */
  isFailed: boolean;
}

/** The counts in the store now, with the rooms list the shell holds. */
export function tabCounts(state: AppState, rooms: RoomCounts | null): TabCounts {
  return {
    chatNew: chatNewCount(state),
    needsYou: state.tasks?.needsYou ?? 0,
    voiceRunning: state.server ? state.server.voice.running : null,
    rooms,
  };
}

/** `N new`, else `N to vote`; `?` when the counts can't be trusted to say there is nothing. */
function roomsWords(rooms: RoomCounts | null): string {
  if (!rooms) return "";
  if (rooms.isFailed) return "?";
  const { unread, toVote } = rooms;
  if (unread !== null && unread > 0) return `${unread} new`;
  if (toVote !== null && toVote > 0) return `${toVote} to vote`;
  return unread === null || toVote === null ? "?" : "";
}

/**
 * The words under each tab; "" where there is nothing to say.
 *
 * @param counts See `TabCounts`.
 * @returns One string per tab.
 */
export function tabWords(counts: TabCounts): Record<MobileTab, string> {
  const voice = counts.voiceRunning === null ? "" : counts.voiceRunning ? "running" : "stopped";
  return {
    home: "",
    chat: newWords(counts.chatNew) ?? "",
    tasks: needsYouWords(counts.needsYou) ?? "",
    voice,
    rooms: roomsWords(counts.rooms),
  };
}
