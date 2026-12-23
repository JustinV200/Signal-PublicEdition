// What a direct message's state says (spec 16), and the questions asked before it changes
// something. `name` is always `keyedName`, so a chosen name never stands without its key. Pure.
import type { DmRow } from "../../../../api/rooms";

/** Why nothing can be written in this direct message; null when it can. */
export function dmBlock(dm: Pick<DmRow, "state">): string | null {
  switch (dm.state) {
    case "open":
      return null;
    case "waiting":
      return "Nobody can write until they accept";
    case "ended":
      return "This direct message has ended";
    default:
      return "Couldn't check this direct message";
  }
}

export const WAITING_WORDS = (name: string) => `Waiting for ${name} to accept.`;
export const ENDED_WORDS = "Ended for both of you. What was written stays readable.";
export const UNKNOWN_WORDS = "Couldn't check this direct message";

/** `path`: the folder, when an earlier share left one, or "". Files put in it since will go. */
export function shareQuestion(name: string, theySaidYes: boolean, path: string): string {
  const files = path ? `Files in ${path}` : "Files in this folder";
  const starts = theySaidYes
    ? `${name} already said yes, so it starts at once.`
    : `It starts once ${name} says yes too.`;
  return (
    `${files} will sync to ${name}. Agents on this PC can see the folder and its files, as ` +
    `with any room folder. ${starts}`
  );
}
export const STOP_HINT = "Stops it for both of you. Files already there stay on both PCs.";

export const END_QUESTION = (name: string) =>
  `End this direct message with ${name} for both of you? Neither of you can write here any ` +
  "more. You both keep the messages and any files. Either of you can start a new one.";
export const CANCEL_REQUEST_QUESTION = (name: string) =>
  `Cancel your request to ${name}? They can't accept it any more.`;

const BLOCKED_PEOPLE =
  "They can't send you message requests or room invites any more. They see that it ended, " +
  "not that you blocked them. Rooms you share don't change.";

export const BLOCK_QUESTION = (name: string) =>
  `Block ${name}? This ends the direct message for both of you. ${BLOCKED_PEOPLE}`;

/** From a request card: there is no message to end. */
export const BLOCK_REQUEST_QUESTION = (name: string) =>
  `Block ${name}? They can't send you message requests or room invites any more. ` +
  "Rooms you share don't change.";

/** Where the folder's two yeses stand. */
export function folderWords(dm: DmRow, name: string, path: string): string {
  if (dm.folder) {
    return dm.filesFolder === null ? "Making the folder…" : `Files in ${path} sync to ${name}.`;
  }
  if (dm.you) return `You said yes. It starts when ${name} does too.`;
  if (dm.them) return `${name} said yes. It starts when you do too.`;
  return "Chat only. Nothing but messages is shared.";
}
