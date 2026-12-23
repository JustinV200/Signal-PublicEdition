// What the review page warns of and what it hasn't opened, counted in one place so the files,
// the top of the page and the Approve bar say the same numbers. Pure; reads no file text.
import type { Reading, RowReading } from "./reading/readReview";
import { onlyDescribes } from "./reading/skillKeys";
import type { SkillKeys } from "./reading/skillKeys";
import { drawnFor, hiddenWords } from "./reviewModel";
import type { Asked } from "./reviewModel";

const CLOSED: Asked = { isWhole: false };
// Said of the diff by name: the row keeps it on the whole-file view, where nothing is marked.
const LINE_ENDS_WORDS =
  "! Some changed lines end differently. In the diff, <CR> means a Windows line ending (CRLF) and no mark means LF.";

/** A file row's `!` lines: hidden characters in its text and its name, and line endings. */
export function rowWarnings({ found, nameFound, isLineEndMarked }: RowReading): string[] {
  const inName = hiddenWords(nameFound.hidden, nameFound.breaks);
  return [
    hiddenWords(found.hidden, found.breaks),
    inName && `${inName} in its name`,
    isLineEndMarked ? LINE_ENDS_WORDS : "",
  ].filter(Boolean);
}

/** Whether SKILL.md's keys stand in a `!` banner: blocked, or more than a description. */
export function isKeyWarning(keys: SkillKeys): boolean {
  return keys.kind === "blocked" || !onlyDescribes(keys.keys.map(({ key }) => key));
}

/** How many `!` warnings stand above the Approve bar; `isChanged` for the changed banner. */
export function warningCount(reading: Reading | "failed" | null, isChanged: boolean): number {
  const banner = isChanged ? 1 : 0;
  if (reading === null) return banner;
  if (reading === "failed") return banner + 1;
  const { keys, notices, rows } = reading;
  const inRows = rows.reduce((sum, row) => sum + rowWarnings(row).length, 0);
  return banner + (isKeyWarning(keys) ? 1 : 0) + notices.length + inRows;
}

/** `! 3 warnings above`; "" without one. */
export function warningsWords(count: number): string {
  if (!count) return "";
  return `! ${count.toLocaleString("en-US")} ${count === 1 ? "warning" : "warnings"} above`;
}

/**
 * Whether every line of a row's file is on the page. A removed or binary file has none to
 * show; a diff shows only what changed.
 */
function isAllOnPage(row: RowReading, asked: Asked): boolean {
  const { file } = row.row;
  if (!file || file.binary) return true;
  const { view, drawn } = drawnFor(row, asked);
  return view === "whole" && drawn !== null && drawn.more === null;
}

/** How many files can't be shown at all: binary ones, and rows that couldn't be read. */
export function binaryCount(reading: Reading | "failed" | null): number {
  if (reading === null || reading === "failed") return 0;
  return reading.rows.filter(({ row }) => row.file?.binary).length;
}

/** `2 binary files can't be shown`; "" without one. */
export function binaryWords(count: number): string {
  if (!count) return "";
  const files = count === 1 ? "binary file" : "binary files";
  return `${count.toLocaleString("en-US")} ${files} can't be shown`;
}

/** How many files aren't shown, or are only partly shown; binary ones are counted apart. */
export function notShownCount(
  reading: Reading | "failed" | null,
  asked: ReadonlyMap<number, Asked>,
): number {
  if (reading === null || reading === "failed") return 0;
  return reading.rows.filter((row, index) => !isAllOnPage(row, asked.get(index) ?? CLOSED)).length;
}

/** `12 files aren't shown or are only partly shown`; "" when everything is. */
export function notShownWords(count: number): string {
  if (!count) return "";
  const files = count === 1 ? "file isn't shown or is" : "files aren't shown or are";
  return `${count.toLocaleString("en-US")} ${files} only partly shown`;
}
