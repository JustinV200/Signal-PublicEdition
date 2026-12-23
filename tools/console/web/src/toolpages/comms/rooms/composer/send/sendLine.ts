// What Send would do with a `/name` draft, for the line above the box. It asks the same
// resolver and the same sources Send does, so the two can't disagree.
import { draftMessage } from "../../../../../shell/home/composer";
import type { RoomSource } from "../parts";
import { mergeSources } from "../source";
import { resolve } from "./resolve";

const SHARED_WORDS = "Two skills have this name. Send asks which.";
const WONT_SEND_WORDS = "This won't send.";

/** @returns the line; null for a plain message, which goes where the room's line says. */
export function sendLine(
  draft: string,
  picked: Parameters<typeof draftMessage>[1],
  commands: RoomSource,
  skills: RoomSource,
): string | null {
  const message = draftMessage(draft.trim(), picked, false);
  if (message.kind === "text") return null;
  // The box asks "which one?" on just this test.
  if (!message.row && mergeSources(commands, skills).choicesFor(message.name).length > 1) {
    return SHARED_WORDS;
  }
  const found = resolve(message, commands, skills);
  if ("words" in found) return WONT_SEND_WORDS;
  const source = found.row.kind === "skill" ? skills : commands;
  return source.line({ ...message, row: found.row }) ?? WONT_SEND_WORDS;
}
