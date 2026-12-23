// What changing the mode does, and what each member's line says. Pure.
import type { Member, RoomMode } from "../../../../../api/rooms";
import { MODE_NAMES, MODES } from "../../../../../rooms";
import type { MarkShape } from "../../../../../ui";

/** The lines under the radios for moving from `from` to `to`; none when they are the same. */
export function changeWords(from: RoomMode, to: RoomMode, canOptIn: boolean): string[] {
  if (from === to) return [];
  // MODES lists the most trusting first.
  if (MODES.indexOf(to) < MODES.indexOf(from)) {
    const raise = "Each member moves up only when they opt in. You move up at once.";
    return canOptIn ? [raise] : [raise, "Opting in from this console: Not available yet."];
  }
  const lower = "Applies to everyone at once.";
  return from === "full_trust" ? [`${lower} File and skill sync stop; copies stay.`] : [lower];
}

/** Whether a member is in the room's mode; a mode that couldn't be read says so. */
export function optInWords(member: Pick<Member, "mode" | "optedIn">): {
  shape: MarkShape | null;
  words: string;
} {
  if (member.optedIn) return { shape: "check", words: "opted in" };
  if (member.mode === null) return { shape: null, words: "? couldn't check" };
  return { shape: "ring", words: `hasn't opted in: still ${MODE_NAMES[member.mode]}` };
}
