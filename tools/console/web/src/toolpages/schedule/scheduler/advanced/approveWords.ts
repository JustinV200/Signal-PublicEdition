// What `commands set` answered, in the page's words (ds7 6). The route answers 200 with the
// scheduler's JSON for Deny, no answer and a bad entry alike, so this tells them apart: a
// refusal on the whole list is the owner's Deny (or no answer: `timedOut`), a `commands.<name>`
// key is one entry the scheduler's loader refused.
import { getCommands, setCommands } from "../../../../api/scheduler";
import type { CommandsReply } from "../../../../api/scheduler";
import { parseAdvanced } from "./commandsModel";
import type { AdvancedView, CommandList } from "./commandsModel";

export const WAITING_WORDS = "Waiting for your Allow on the desktop…";
export const APPROVED_WORDS = "✓ Approved and saved.";
export const DENIED_WORDS = "✗ Denied on the desktop: the list is unchanged.";
/** The desktop dialog waits this long (the scheduler's own limit). */
export const DIALOG_WAIT_S = 120;
export const NO_ANSWER_WORDS = `✗ No answer in ${DIALOG_WAIT_S} s: the list is unchanged.`;
/** The setter's own sentence for the owner's Deny (`tools/scheduler/.../commands/setter.py`). */
export const SETTER_DENY_WORDS = "Not saved: the desktop dialog wasn't allowed.";
const ROW_KEY = "commands.";

/** The result line, and the words for entries the scheduler refused (by entry name). */
export interface ApproveOutcome {
  isApproved: boolean;
  words: string;
  rowErrors: Record<string, string>;
}

/** Words one answer of `commands set`. */
export function approveOutcome(reply: CommandsReply): ApproveOutcome {
  if (reply.ok) return { isApproved: true, words: APPROVED_WORDS, rowErrors: {} };
  const rowErrors: Record<string, string> = {};
  for (const [key, words] of Object.entries(reply.errors)) {
    if (key.startsWith(ROW_KEY)) rowErrors[key.slice(ROW_KEY.length)] = words;
  }
  const rowCount = Object.keys(rowErrors).length;
  if (rowCount > 0) {
    const count = `${rowCount} ${rowCount === 1 ? "command needs" : "commands need"} fixing`;
    return { isApproved: false, words: `✗ Not saved: ${count}`, rowErrors };
  }
  if (reply.timedOut) return { isApproved: false, words: NO_ANSWER_WORDS, rowErrors };
  // Other whole-list refusals (too many commands, too long to show) came before any dialog.
  const listWords = reply.errors.commands;
  if (listWords === SETTER_DENY_WORDS) return { isApproved: false, words: DENIED_WORDS, rowErrors };
  if (listWords) return { isApproved: false, words: `✗ ${listWords}`, rowErrors };
  // No `commands` words: say what did come back, never "Denied" (the owner may not have been asked).
  const other = reply.error || Object.values(reply.errors)[0] || "the scheduler gave no reason";
  return { isApproved: false, words: `✗ Not saved: ${other}`, rowErrors };
}

/** Sends the list to the desktop dialog and words the answer; a failed request reads `✗ <message>`. */
export async function approveList(list: CommandList): Promise<ApproveOutcome> {
  try {
    return approveOutcome(await setCommands(list));
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return { isApproved: false, words: `✗ ${message}`, rowErrors: {} };
  }
}

/** The saved list as the scheduler holds it now; null when it can't be read. */
export async function readSavedCommands(): Promise<AdvancedView | null> {
  try {
    return parseAdvanced(await getCommands());
  } catch {
    return null;
  }
}
