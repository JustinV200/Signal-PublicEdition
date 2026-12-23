// "Show the rest" of a whole review: one step's budget, spent on the files not yet drawn to
// their last line, in order. Pure; reads file text, so it runs on a click, never on a render.
import { drawMore, startDrawing, STEP } from "../code/codeText";
import { drawnFor } from "../reviewModel";
import type { Asked } from "../reviewModel";
import type { Reading } from "./readReview";

/** With less than this left of a step, the next file waits for the next click. */
const MIN_CHARS = 1000;

const charsOf = (lines: readonly string[]) => lines.reduce((sum, line) => sum + line.length, 0);

/** What is asked of the rows after one more step. A diff is left alone: it isn't the file. */
export function drawNext(
  reading: Reading,
  asked: ReadonlyMap<number, Asked>,
): ReadonlyMap<number, Asked> {
  const next = new Map(asked);
  const left = { ...STEP };
  for (const [index, row] of reading.rows.entries()) {
    if (left.lines <= 0 || left.chars < MIN_CHARS) break;
    const { file } = row.row;
    if (!file || file.binary) continue;
    const before = asked.get(index) ?? { isWhole: false };
    const { drawn } = drawnFor(row, { ...before, isWhole: true });
    if (drawn && drawn.more === null) continue;
    const text = file.text ?? "";
    const after = drawn ? drawMore(text, drawn, left) : startDrawing(text, left);
    left.lines -= after.lines.length - (drawn?.lines.length ?? 0);
    left.chars -= charsOf(after.lines) - charsOf(drawn?.lines ?? []);
    next.set(index, { ...before, isWhole: true, whole: after });
  }
  return next;
}
