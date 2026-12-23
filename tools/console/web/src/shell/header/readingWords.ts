// The words for "no usage reading", shared by the header and the Usage page so
// there is one copy: when the newest reading was, and where it came from.
import type { LastReading } from "../../api";
import { formatDayClock, formatDayLabel, formatRelative } from "../../time";

/** The short source, for the header. An unknown source shows as its raw string. */
export const SOURCE_WORDS: Readonly<Record<string, string>> = {
  status_line: "status line only",
  stream: "agent stream",
  "claude /usage": "claude /usage poll",
};

/** The source as a sentence part, for tooltips and the page. */
export const SOURCE_SENTENCE: Readonly<Record<string, string>> = {
  status_line: "Claude Code's status line (terminal sessions only)",
  stream: "the sessions daemon's agent stream",
  "claude /usage": "the claude /usage poll",
};

/** The source as `from ...`, for a reading's line on the Usage page. */
const SOURCE_FROM: Readonly<Record<string, string>> = {
  status_line: "from the status line",
  stream: "from the agent stream",
  "claude /usage": "from claude /usage",
};

/** `status line only`, or the raw source when it isn't one we know. */
export const sourceWords = (source: string): string => SOURCE_WORDS[source] ?? source;

/** `from claude /usage`, or `from <raw source>` when it isn't one we know. */
export const sourceFrom = (source: string): string => SOURCE_FROM[source] ?? `from ${source}`;

/** `Claude Code's status line (terminal sessions only)`, or the raw source. */
export const sourceSentence = (source: string): string => SOURCE_SENTENCE[source] ?? source;

/** The header text with no reading: `No usage reading since Thu 10 Dec · source: status line only`. */
export function noReadingShort(last: LastReading | null, now: number): string {
  if (!last?.at) return "No usage reading yet · no session has reported one";
  return `No usage reading since ${formatDayLabel(last.at, now)} · source: ${sourceWords(last.source)}`;
}

/** The header tooltip: the full sentence with the time, the age and why. */
export function noReadingTitle(last: LastReading | null, now: number): string {
  if (!last?.at) return "No Claude Code session has reported usage to the usage tool yet.";
  const when = `${formatDayClock(last.at, now)} (${formatRelative(last.at, now)})`;
  const tail =
    last.source === "status_line" ? " Headless and VS Code sessions don't report usage yet." : "";
  return `The newest usage reading is from ${when}, from ${sourceSentence(last.source)}.${tail}`;
}
