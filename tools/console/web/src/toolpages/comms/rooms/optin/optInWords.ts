// The opt-in card's and pane's words. Pure.
import type { RoomHead, SettingsPart } from "../../../../api/rooms";
import { MODE_NAMES } from "../../../../rooms";
import type { Known } from "../settings/form";

export const STEP_DOWN =
  "You can't step back down yourself: the owner lowers the room, or you leave.";
export const CHANGED = "The room changed while you were reading. Look again.";
export const ON_DESKTOP = "Opting in asks on this PC's desktop.";

export const cardWords = (room: Pick<RoomHead, "mode" | "yourMode">) =>
  `This room was raised to ${MODE_NAMES[room.mode]}. You stay at ${MODE_NAMES[room.yourMode]} ` +
  "until you opt in.";

export const nothingWords = (room: Pick<RoomHead, "mode" | "yourMode">) =>
  room.mode === room.yourMode
    ? `You and this room are both at ${MODE_NAMES[room.mode]}.`
    : `This room is at ${MODE_NAMES[room.mode]} now.`;

type Sharing = NonNullable<SettingsPart["fileSharing"]>;

const SHARING: Record<Sharing, { isWarning: boolean; words: string }> = {
  on: {
    isWarning: true,
    words:
      "Agents on this PC can put files in this room without asking you. Change it in Settings.",
  },
  ask: {
    isWarning: false,
    words: "Agents on this PC can put files in this room when you say yes to each.",
  },
  off: { isWarning: false, words: "Agents on this PC can't put files in this room." },
};

/** The line about agents and files, from what the daemon reports; null when it has no such thing. */
export function sharingLine(known: Known<Sharing>): { isWarning: boolean; words: string } | null {
  if (known.kind === "known") return SHARING[known.value];
  if (known.kind === "notBuilt") return null;
  return {
    isWarning: false,
    words: "? Couldn't check whether agents on this PC may put files in this room.",
  };
}
