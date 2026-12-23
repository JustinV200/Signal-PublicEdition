// What a skill's text looks like on the review page: everything that hides, reorders or piles
// up is spelled out, and ordinary writing and emoji are left alone.
import { describe, expect, it } from "vitest";
import { countHidden, visibleText } from "../../src/ui";

/** An accent (U+0301), which stacks on the letter before it. */
const ACCENT = "\u0301";
const ENGLAND = "\u{1F3F4}\u{E0067}\u{E0062}\u{E0065}\u{E006E}\u{E0067}\u{E007F}";

describe("visibleText", () => {
  it.each([
    ["no-break space", "a\u00A0b", "a<U+00A0>b", 1, 0],
    ["zero width space", "a\u200Bb", "a<U+200B>b", 1, 0],
    ["right to left override", "a\u202Eb", "a<U+202E>b", 1, 0],
    ["byte order mark", "\uFEFF---", "<U+FEFF>---", 1, 0],
    ["lone CR", "a\rb", "a<U+000D line break>b", 1, 1],
    ["CRLF, tabs, spaces", "a  b\r\n\tc\n", "a  b\r\n\tc\n", 0, 0],
    ["tag character", "a\u{E0041}", "a<U+E0041>", 1, 0],
    ["Hangul filler", "a\u3164", "a<U+3164>", 1, 0],
    ["blank braille", "a\u2800", "a<U+2800>", 1, 0],
    ["line separator", "a\u2028b", "a<U+2028 line break>b", 1, 1],
    ["soft hyphen", "a\u00ADb", "a<U+00AD>b", 1, 0],
    ["lone surrogate", "a\uD800b", "a<U+D800>b", 1, 0],
    ["seven accents", `e${ACCENT.repeat(7)}`, `e${ACCENT.repeat(4)}${"<U+0301>".repeat(3)}`, 3, 0],
    ["Thai", "ที่นี่", "ที่นี่", 0, 0],
    ["Hebrew", "שָׁלוֹם", "שָׁלוֹם", 0, 0],
    ["warning sign", "\u26A0\uFE0F", "\u26A0\uFE0F", 0, 0],
    ["keycap", "1\uFE0F\u20E3", "1\uFE0F\u20E3", 0, 0],
    ["joined emoji", "\u{1F469}\u200D\u{1F4BB}", "\u{1F469}\u200D\u{1F4BB}", 0, 0],
    ["flag of England", ENGLAND, ENGLAND, 0, 0],
    ["selector after a letter", "a\uFE0F", "a<U+FE0F>", 1, 0],
    ["flag with other tags", "\u{1F3F4}\u{E0041}\u{E007F}", "\u{1F3F4}<U+E0041><U+E007F>", 2, 0],
    ["null notehead, filler", "\u{1D159}\u{16FE4}", "<U+1D159><U+16FE4>", 2, 0],
    ["object replacement", "a\uFFFC", "a<U+FFFC>", 1, 0],
    ["Egyptian blanks", "a\u{13441}\u{13442}b", "a<U+13441><U+13442>b", 2, 0],
  ])("%s", (_case, text, shown, hidden, breaks) => {
    expect(visibleText(text)).toMatchObject({ shown, hidden, breaks });
    expect(countHidden(text)).toEqual({ hidden, breaks });
  });
});
