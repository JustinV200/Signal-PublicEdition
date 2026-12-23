// The code block's drawing rules: one step's work has a limit whatever a file holds, and
// drawing on to the end gives back every character exactly once, never split.
import { describe, expect, it } from "vitest";
import {
  drawMore,
  FIRST_VIEW,
  PAGE_VIEW,
  startDrawing,
  STEP,
  takeView,
} from "../../../../src/skills/review/code/codeText";
import type { Drawn } from "../../../../src/skills/review/code/codeText";
import { countHidden } from "../../../../src/ui";

const MB = 1024 * 1024;
const ACCENT = "\u0301";
// Line ends (the CR of a CRLF) don't count against the cap.
const drawnChars = (drawn: Drawn) =>
  drawn.lines.reduce((sum, line) => sum + line.replace(/\r$/, "").length, 0);

describe("drawMore on a 5 MB single line", () => {
  it.each([
    ["plain text", "a".repeat(5 * MB)],
    ["control characters", "\x01".repeat(5 * MB)],
    ["stacked accents", `e${ACCENT.repeat(5 * MB)}`],
  ])("keeps the first view and one step under the cap: %s", (_case, text) => {
    const first = startDrawing(text);
    const next = drawMore(text, first, STEP);
    expect(drawnChars(first)).toBeLessThanOrEqual(FIRST_VIEW.chars);
    expect(drawnChars(next) - drawnChars(first)).toBeLessThanOrEqual(STEP.chars);
    expect(next.at).toBeGreaterThan(first.at);
    expect(next.lines).toHaveLength(1);
  });
});

describe("takeView", () => {
  it.each([
    ["long lines", "a".repeat(30_000)],
    ["many lines", "x\n".repeat(900)],
    ["control characters", "\x01".repeat(16_000)],
  ])("spends one budget over 300 files of %s", (_case, text) => {
    const left = { ...PAGE_VIEW };
    const views = Array.from({ length: 300 }, () => takeView(text, left));
    const drawn = views.filter((view) => view !== null);
    expect(drawn.reduce((sum, view) => sum + drawnChars(view), 0)).toBeLessThanOrEqual(
      PAGE_VIEW.chars,
    );
    expect(drawn.reduce((sum, view) => sum + view.lines.length, 0)).toBeLessThanOrEqual(
      PAGE_VIEW.lines,
    );
    // The budget goes in order: the first file is drawn, the last isn't.
    expect(views[0]).not.toBeNull();
    expect(views[299]).toBeNull();
  });
});

describe("a cut line", () => {
  it("counts what is left of it without its CRLF", () => {
    expect(startDrawing(`${"a".repeat(30_000)}\r\nb`).lineLeft).toBe(10_000);
  });
});

describe("a drawing's button", () => {
  it.each([
    ["all of it drawn", "x\n".repeat(40), null],
    ["short lines", "x\n".repeat(312), "Show all 312 lines"],
    ["more lines than a step", "x\n".repeat(100_000), "Show more"],
    ["a rest that marks could push past a step", "a".repeat(40_000), "Show more"],
    ["marks that fill many steps", `${"\x01".repeat(1000)}\n`.repeat(150), "Show more"],
    ["one long line", "a".repeat(30_000), "Show the rest"],
  ])("promises only what one click does: %s", (_case, text, label) => {
    const first = startDrawing(text);
    expect(first.more).toBe(label);
    if (label?.startsWith("Show all") || label === "Show the rest") {
      expect(drawMore(text, first, STEP).at).toBe(text.length);
    }
  });
});

// Nothing here holds "<", so a mark can be turned back into its character.
const PIECES = [
  ..."ab ",
  "\t",
  "\n",
  "\r\n",
  "\r",
  "\x01",
  "\u200B",
  "\u2028",
  ACCENT,
  ACCENT.repeat(7),
  "\u{1F600}",
  "\u{1F469}\u200D\u{1F4BB}",
  "\u{1F3F4}\u{E0067}\u{E0062}\u{E0065}\u{E006E}\u{E0067}\u{E007F}",
  "\uD800",
  "\u{13441}",
];
const unmark = (shown: string) =>
  shown.replace(/<U\+([0-9A-F]+)(?: line break)?>/g, (_mark, code: string) =>
    String.fromCodePoint(parseInt(code, 16)),
  );

/** A repeatable random number source (mulberry32). */
function randomFrom(seed: number): (below: number) => number {
  let state = seed;
  return (below) => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) % below;
  };
}

describe("drawMore, pressed to the end", () => {
  const seeds = Array.from({ length: 200 }, (_, index) => index + 1);

  it("gives back every character once and splits none", () => {
    for (const seed of seeds) {
      const random = randomFrom(seed);
      const text = Array.from({ length: 80 }, () => PIECES[random(PIECES.length)]).join("");
      let drawn = startDrawing(text, { lines: 0, chars: 0 });
      for (let step = 0; drawn.at < text.length && step < 500; step += 1) {
        // The smallest budget still fits the longest mark.
        const limits = { lines: 1 + random(4), chars: 20 + random(40) };
        const next = drawMore(text, drawn, limits);
        expect(drawnChars(next) - drawnChars(drawn), `seed ${seed}`).toBeLessThanOrEqual(
          limits.chars,
        );
        // A cut never takes an accent off the letter it sits on.
        const isSplit =
          text[next.at] === ACCENT && /[ab \t]\u0301{0,3}$/.test(text.slice(0, next.at));
        expect(isSplit, `seed ${seed}`).toBe(false);
        drawn = next;
      }
      const shown = drawn.lines.join("\n");
      const source = text.replace(/\n$/, "");
      expect(unmark(shown), `seed ${seed}`).toBe(source);
      // A split pair, CRLF or emoji would show up as a mark the whole text doesn't have.
      const marks = shown.match(/<U\+/g)?.length ?? 0;
      expect(marks, `seed ${seed}`).toBe(countHidden(text).hidden);
    }
  });
});
