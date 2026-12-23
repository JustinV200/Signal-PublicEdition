// Text written by someone else (a skill's files, a path, a room's names) with every character
// that could hide, reorder or pile up spelled out as `<U+XXXX>`, so what is on screen is what
// is there (contract Amendment 7). The value sent back to a server is the original, never this.

/** How many characters are marked, and how many of those are line breaks. */
export interface HiddenCount {
  hidden: number;
  breaks: number;
}

/** Text with its hidden characters spelled out. */
export interface VisibleText extends HiddenCount {
  shown: string;
  /** Where in the source text the marking stopped. */
  to: number;
}

/** The part of a text to mark: from `from`, drawing at most `budget` characters. */
export interface Part {
  from?: number;
  budget?: number;
  /** Stop after the first line end. */
  isOneLine?: boolean;
}

/**
 * Invisible and look-alike characters: controls, format characters, unassigned, every space
 * and separator, the default-ignorables (Hangul fillers, Khmer and Mongolian invisibles), and
 * what else draws nothing: Braille blank, object replacement, musical null notehead, Khitan
 * filler and the two Egyptian blanks. Not covered: combining marks that only change how their
 * neighbours draw (the Myanmar, Khmer and Brahmi joiners among them), which ordinary text in
 * those scripts uses.
 */
const HIDDEN =
  "\\p{C}\\p{Z}\\p{Default_Ignorable_Code_Point}\\u2800\\uFFFC\\u{1D159}\\u{16FE4}\\u{13441}\\u{13442}";
/** The 5th combining mark in a row and on: a tall stack covers the lines above it. */
const STACKED = "(?<=\\p{M}{4})\\p{M}";
// Built with `new RegExp` because TypeScript refuses a `v` literal for ES2022.
/**
 * Where a standard emoji that holds a hidden character (joiner, selector, tag) can start. Other
 * emoji hold none, and not looking them up keeps counting a 5 MB run of them quick.
 */
const EMOJI_START = "(?=\\p{Emoji}\\p{Emoji_Modifier}?[\\u200D\\uFE0F\\u{E0020}-\\u{E007F}])";
// For counting: group 1 (standard emoji, CRLF, tab, newline, plain space) isn't marked.
const IN_TEXT = new RegExp(
  `(${EMOJI_START}\\p{RGI_Emoji}|\\r\\n|[\\t\\n ])|${STACKED}|[${HIDDEN}]`,
  "gv",
);
// For drawing: one unit that a cut can't split. Group 1 is a character to mark, group 2 a line
// end, and anything else is a character or whole emoji with the marks that stay on it.
const UNIT = new RegExp(
  `(${STACKED}|(?!\\r\\n|[\\t\\n ])[${HIDDEN}])|(\\r?\\n)|` +
    `(?:\\p{RGI_Emoji}|[\\s\\S])(?:(?<!\\p{M}{4})[\\p{M}--[${HIDDEN}]])*`,
  "vy",
);
// In a path a plain space is marked too where it would collapse or vanish: at either end, or in
// a run. Emoji joiners are marked: a path is a value, not prose.
const IN_PATH = new RegExp(`${STACKED}|[[${HIDDEN}]--[ ]]|^ | $| (?= )|(?<= ) `, "gv");
/** The characters, other than "\n", that some programs read as the end of a line. */
const LINE_BREAKS = /[\r\v\f\x1c-\x1e\x85\u2028\u2029]/;

const mark = (character: string) => {
  const code = (character.codePointAt(0) ?? 0).toString(16).toUpperCase().padStart(4, "0");
  return `<U+${code}${LINE_BREAKS.test(character) ? " line break" : ""}>`;
};

/**
 * `text` for a code block: each character that hides, reorders or piles up as `<U+XXXX>`. Only
 * the asked part is worked on, and parts drawn one after another join into the whole. Line ends
 * don't count against the budget.
 */
export function visibleText(text: string, part: Part = {}): VisibleText {
  const { from = 0, budget = Infinity, isOneLine = false } = part;
  const out = { shown: "", hidden: 0, breaks: 0, to: from };
  UNIT.lastIndex = from;
  while (out.to < text.length) {
    const match = UNIT.exec(text);
    if (!match) break;
    const [unit, marked, lineEnd] = match;
    const piece = marked ? mark(unit) : unit;
    if (!lineEnd && out.shown.length + piece.length > budget) break;
    out.shown += piece;
    out.to += unit.length;
    if (lineEnd && isOneLine) break;
    if (!marked) continue;
    out.hidden += 1;
    if (LINE_BREAKS.test(unit)) out.breaks += 1;
  }
  return out;
}

/** What `visibleText` would mark, without building the text. */
export function countHidden(text: string): HiddenCount {
  const count = { hidden: 0, breaks: 0 };
  IN_TEXT.lastIndex = 0;
  for (let match = IN_TEXT.exec(text); match; match = IN_TEXT.exec(text)) {
    if (match[1] !== undefined) continue;
    count.hidden += 1;
    if (LINE_BREAKS.test(match[0])) count.breaks += 1;
  }
  return count;
}

/** `text` as one line (a path or name), also marking spaces that would collapse. */
export function visiblePath(text: string): string {
  return text.replace(IN_PATH, mark);
}
