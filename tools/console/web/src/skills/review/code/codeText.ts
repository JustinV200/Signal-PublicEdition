// What a review's code blocks draw: a diff's Windows line endings when they differ, and a long
// text a step at a time, each step capped in lines and in characters and marked only then. The
// first view also has one budget for the whole page. These read a file's text, so they run off
// the render (while the review is read, or on a click) and the page draws what they return.
import { visibleText } from "../../../ui";

/** A unified diff's first lines: `--- installed` and `+++ import`. */
const HEADER_LINES = 2;
const CR = "\r";
const CR_MARK = "<CR>";

/** The most lines, and about how many drawn characters, one draw adds. */
export interface Limits {
  lines: number;
  chars: number;
}
export const FIRST_VIEW: Limits = { lines: 40, chars: 20_000 };
export const STEP: Limits = { lines: 5000, chars: 200_000 };
/** What all the files of a review may draw together before anything is clicked. */
export const PAGE_VIEW: Limits = { lines: 5000, chars: 200_000 };
/** With less than this left of the page's budget, a file isn't started at all. */
const MIN_VIEW_CHARS = 1000;
/** The widest one character draws: `<U+000D line break>`. */
const MARK_WIDTH = 19;

/** A text drawn so far, with everything the block says about what is left. */
export interface Drawn {
  /** The drawn (marked) text of each line. */
  lines: string[];
  /** How far into the source the drawing reaches. */
  at: number;
  /** The text's lines in all. */
  total: number;
  /** Source characters still to draw of the line the drawing stopped inside; 0 between lines. */
  lineLeft: number;
  /** What the button that draws on says; null when nothing is left. */
  more: string | null;
}

/** Whether `at` is inside a line rather than at the start of one. */
const isMidLine = (text: string, at: number) => at > 0 && text[at - 1] !== "\n";

/** The text's real lines, split on "\n" only. A last line that is empty isn't one. */
export function countLines(text: string): number {
  let count = 0;
  for (let at = text.indexOf("\n"); at >= 0; at = text.indexOf("\n", at + 1)) count += 1;
  return isMidLine(text, text.length) ? count + 1 : count;
}

function leftOfLine(text: string, at: number): number {
  if (!isMidLine(text, at) || at >= text.length) return 0;
  const newline = text.indexOf("\n", at);
  let end = newline < 0 ? text.length : newline;
  if (newline >= 0 && text[end - 1] === CR) end -= 1;
  return end - at;
}

/**
 * The button's words. "Show all" is promised only when the rest fits one step even if every
 * character of it had to be marked, so it is never untrue and nothing is read to say it.
 */
function moreWords(text: string, at: number, total: number, drawnLines: number): string | null {
  if (at >= text.length) return null;
  const fits = total - drawnLines <= STEP.lines && (text.length - at) * MARK_WIDTH <= STEP.chars;
  if (!fits) return "Show more";
  return total === 1 ? "Show the rest" : `Show all ${total.toLocaleString("en-US")} lines`;
}

/** `drawn` plus the next step of `text`. A cut line goes on under its own number. */
export function drawMore(text: string, drawn: Drawn, limits: Limits = STEP): Drawn {
  const lines = [...drawn.lines];
  let { at } = drawn;
  let chars = 0;
  for (let row = 0; row < limits.lines && at < text.length; row += 1) {
    const budget = limits.chars - chars;
    const part = visibleText(text, { from: at, budget, isOneLine: true });
    if (part.to === at) break;
    const shown = part.shown.replace(/\n$/, "");
    if (isMidLine(text, at)) lines[lines.length - 1] += shown;
    else lines.push(shown);
    chars += shown.length;
    at = part.to;
  }
  const more = moreWords(text, at, drawn.total, lines.length);
  return { lines, at, total: drawn.total, lineLeft: leftOfLine(text, at), more };
}

/** The first view of a text. */
export function startDrawing(text: string, limits: Limits = FIRST_VIEW): Drawn {
  const nothing = { lines: [], at: 0, total: countLines(text), lineLeft: 0, more: null };
  return drawMore(text, nothing, limits);
}

/**
 * The next file's first view out of what is `left` of the page's budget, which it spends; null
 * once the budget no longer reaches it (nothing of it is marked).
 */
export function takeView(text: string, left: Limits): Drawn | null {
  if (left.lines <= 0 || left.chars < MIN_VIEW_CHARS) return null;
  const drawn = startDrawing(text, {
    lines: Math.min(FIRST_VIEW.lines, left.lines),
    chars: Math.min(FIRST_VIEW.chars, left.chars),
  });
  left.lines -= drawn.lines.length;
  left.chars -= drawn.lines.reduce((sum, line) => sum + line.length, 0);
  return drawn;
}

/** A diff with `<CR>` at the end of each CRLF line, when its changed lines end in different ways. */
export function markLineEnds(diff: string): { text: string; isMarked: boolean } {
  const lines = diff.split("\n");
  const changed = lines
    .slice(HEADER_LINES)
    .filter((line) => line.startsWith("+") || line.startsWith("-"));
  // A file that is CRLF throughout stays unmarked: only a difference is worth a mark.
  const isMarked =
    changed.some((line) => line.endsWith(CR)) && changed.some((line) => !line.endsWith(CR));
  if (!isMarked) return { text: diff, isMarked };
  const marked = lines.map((line) => (line.endsWith(CR) ? line.slice(0, -1) + CR_MARK : line));
  return { text: marked.join("\n"), isMarked };
}
