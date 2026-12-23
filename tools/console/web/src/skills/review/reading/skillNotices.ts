// What the owner should be told before reading a skill: characters that don't show, and
// commands its SKILL.md runs (its keys are skillKeys.ts). Notices only; nothing here
// refuses a skill. It reads SKILL.md's whole text, so it runs while the review is read, never
// on a render.
import type { Review } from "../../../api";

// The two ways a skill runs a command: !`command` inline, and a ```! block, which the CLI finds
// anywhere in the text. Counting one too many is fine; missing one isn't. (No `{3,}: it would
// backtrack for minutes over megabytes of backticks.)
const COMMANDS = [/!`[^`]+`/g, /```!|~~~!/g];

/** The review's notices (the page puts `!` before each); none for an ordinary skill. */
export function skillNotices(review: Review, hiddenFiles: number): string[] {
  const notices: string[] = [];
  if (hiddenFiles) {
    const which = hiddenFiles === 1 ? "1 file holds" : `${hiddenFiles} files hold`;
    notices.push(`${which} characters that don't show. They are marked like <U+200B>.`);
  }
  const main = review.files.find((file) => file.path === "SKILL.md")?.text ?? "";
  const commands = COMMANDS.reduce((sum, rule) => sum + (main.match(rule)?.length ?? 0), 0);
  if (commands) {
    const noun = commands === 1 ? "command" : "commands";
    notices.push(`It can run ${commands.toLocaleString("en-US")} ${noun} when it is used.`);
  }
  return notices;
}
