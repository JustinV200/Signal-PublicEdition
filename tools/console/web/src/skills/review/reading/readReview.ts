// Everything the review page works out from the files' text, once per review and off the
// render: hidden-character counts, the diff with its line endings marked, the first view of
// each file within the page's budget, and the notices. It goes a file at a time and gives the
// page its turn in between, so a large skill never freezes it.
import type { Review } from "../../../api";
import { countHidden, visiblePath } from "../../../ui";
import type { HiddenCount } from "../../../ui";
import { markLineEnds, PAGE_VIEW, takeView } from "../code/codeText";
import type { Drawn } from "../code/codeText";
import { fileRows } from "../reviewModel";
import type { FileRowModel } from "../reviewModel";
import { skillNotices } from "./skillNotices";
import { skillKeys } from "./skillKeys";
import type { SkillKeys } from "./skillKeys";

/** One row of the file list, read. */
export interface RowReading {
  row: FileRowModel;
  /** The hidden characters of the file's own text, never the diff's. */
  found: HiddenCount;
  /** The characters of the path that are marked where it shows. */
  nameFound: HiddenCount;
  /** The diff to show, line endings marked; null when the row has none. */
  diffText: string | null;
  /** `diffText !== null`, so a render can ask without touching the text. */
  hasDiff: boolean;
  isLineEndMarked: boolean;
  /** The first view of the diff, or of the file without one; null when the file starts closed. */
  first: Drawn | null;
}

export interface Reading {
  rows: RowReading[];
  /** SKILL.md's keys, or why they can't all be shown. */
  keys: SkillKeys;
  notices: string[];
}

/** How much text is read before the page gets a turn. */
const TURN_CHARS = 200_000;
/** Long enough for the page to be painted before reading starts. */
const PAINT_MS = 50;

/** The marks written in `text`, and how many of them are line breaks. */
function marksIn(text: string): HiddenCount {
  const marks = text.match(/<U\+[0-9A-F]+( line break)?>/g) ?? [];
  return { hidden: marks.length, breaks: marks.filter((mark) => mark.endsWith("break>")).length };
}

/** The marks `visiblePath` adds to a path: what of it doesn't show as it is. */
function countInName(path: string): HiddenCount {
  // A name can hold a mark written out; that one isn't ours.
  const [shown, written] = [marksIn(visiblePath(path)), marksIn(path)];
  return { hidden: shown.hidden - written.hidden, breaks: shown.breaks - written.breaks };
}

/** A row's reading, and how many characters it took. */
function readRow(row: FileRowModel, budget: typeof PAGE_VIEW): [RowReading, number] {
  const whole = row.file && !row.file.binary ? (row.file.text ?? "") : null;
  const ends = markLineEnds(row.diff);
  const diffText = whole !== null && row.change === "changed" && row.diff ? ends.text : null;
  const found = countHidden(whole ?? "");
  const first = whole === null ? null : takeView(diffText ?? whole, budget);
  const reading = {
    row,
    found,
    nameFound: countInName(row.path),
    diffText,
    hasDiff: diffText !== null,
    isLineEndMarked: ends.isMarked,
    first,
  };
  return [reading, (whole?.length ?? 0) + row.diff.length];
}

/** Reads a review, yielding the size of each file as it is done. */
function* steps(review: Review): Generator<number, Reading> {
  const budget = { ...PAGE_VIEW };
  const rows: RowReading[] = [];
  for (const row of fileRows(review)) {
    const [reading, chars] = readRow(row, budget);
    rows.push(reading);
    yield chars;
  }
  const hiddenFiles = rows.filter(
    ({ found, nameFound }) => found.hidden + nameFound.hidden > 0,
  ).length;
  const main = review.files.find((file) => file.path === "SKILL.md");
  const keys = skillKeys(main && !main.binary ? (main.text ?? null) : null);
  return { rows, keys, notices: skillNotices(review, hiddenFiles) };
}

/** The whole reading at once. */
export function readReview(review: Review): Reading {
  const reader = steps(review);
  let step = reader.next();
  while (!step.done) step = reader.next();
  return step.value;
}

/**
 * `readReview` in turns; `onDone` gets the reading, or "failed" when a file couldn't be read.
 * Returns a cancel.
 */
export function readInTurns(
  review: Review,
  onDone: (reading: Reading | "failed") => void,
): () => void {
  const reader = steps(review);
  const turn = () => {
    let done: Reading | null = null;
    try {
      let chars = 0;
      let step = reader.next();
      while (!step.done && chars + step.value < TURN_CHARS) {
        chars += step.value;
        step = reader.next();
      }
      if (step.done) done = step.value;
    } catch {
      onDone("failed");
      return;
    }
    // Outside the try: an error in the callback isn't a failed read.
    if (done) onDone(done);
    else timer = setTimeout(turn, 0);
  };
  let timer = setTimeout(turn, PAINT_MS);
  return () => clearTimeout(timer);
}
