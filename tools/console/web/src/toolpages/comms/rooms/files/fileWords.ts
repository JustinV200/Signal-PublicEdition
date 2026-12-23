// What the Files tab says about a file and about the room's sync. Pure.
import type { FilesPart, RoomFile, RoomHead } from "../../../../api/rooms";
import { MODE_NAMES } from "../../../../rooms";
import { shortAge, toMs } from "../../../../time";
import type { MarkShape } from "../../../../ui";

/** While a byte is missing the line never reads 100%. */
const MOST_PERCENT = 99;

export function fileState(file: RoomFile, now: number): { shape: MarkShape; words: string } {
  if (file.state === "waiting") return { shape: "ring", words: "waiting for sync" };
  if (file.state === "syncing") {
    const { done, size } = file;
    if (done === null || !(size > 0)) return { shape: "half", words: "syncing" };
    const percent = Math.min(MOST_PERCENT, Math.floor((done * 100) / size));
    return { shape: "half", words: `syncing ${percent}%` };
  }
  const at = file.syncedAt === null ? 0 : toMs(file.syncedAt);
  const words = at ? `synced ${shortAge(Math.max(0, now - at))} ago` : "synced";
  return { shape: "check", words };
}

/** You're no longer in the room, so nothing here syncs or can be answered. */
export const isOut = (room: Pick<RoomHead, "standing">): boolean =>
  ["removed", "ended", "left"].includes(room.standing.state);

/** Why files aren't syncing as usual; null when they are. */
export function syncStop(room: RoomHead): { shape: MarkShape | null; words: string } | null {
  if (isOut(room)) {
    return { shape: "square", words: "File sync stopped. Your copy stays here." };
  }
  if (room.standing.state === "unknown") {
    return { shape: null, words: "? Couldn't check if you're still in this room" };
  }
  // A DM's folder has no room mode to fall below.
  const low =
    room.kind === "dm"
      ? null
      : room.mode !== "full_trust"
        ? `this room is now ${MODE_NAMES[room.mode]}`
        : room.yourMode !== "full_trust"
          ? `you're still at ${MODE_NAMES[room.yourMode]} here`
          : null;
  if (low) return { shape: "square", words: `File sync stopped: ${low}. Your copy stays here.` };
  if (room.standing.state === "no_link") {
    return { shape: "half", words: "Read-only: no link · changes wait here until a link returns" };
  }
  return null;
}

export interface TabWords {
  shape: MarkShape | null;
  words: string;
}

/** The words after the tab's label; null for nothing to say. `?` means it couldn't be read. */
export function tabWords(data: FilesPart | null, isFailed: boolean): TabWords | null {
  if (isFailed) return { shape: null, words: "?" };
  if (!data) return null;
  if (data.unchecked.includes("heldDeletes")) return { shape: null, words: "?" };
  const held = data.heldDeletes?.count ?? 0;
  if (held)
    return { shape: null, words: `! ${held} ${held === 1 ? "delete waits" : "deletes wait"}` };
  const syncing = data.rows.filter((row) => row.state === "syncing").length;
  return syncing ? { shape: "half", words: `${syncing} syncing` } : null;
}
