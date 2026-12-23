// Someone else's markdown (U42 plan 4.7): every word shows, hidden characters are spelled out,
// nothing links or loads, and what can't be formatted safely shows as typed.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { OutsideMarkdown, proseText } from "../../../src/markdown";
import { markupOf, tagsOf, wordsOf } from "./drawn";

const shown = (text: string) => wordsOf(markupOf(text));
const isPlain = (text: string) => /^<div class="[^"]*plain[^"]*">/.test(markupOf(text));
const ACTIVE = /^<(?:a|img|input|iframe|form)[\s>/]|\s(?:href|src|style|id)=/;

const MARKS = "\u0301".repeat(4);

describe("OutsideMarkdown", () => {
  it.each<[string, string, string[]]>([
    [
      "a link's address and title",
      '[https://bank.example](https://evil.example "read me")',
      ['https://bank.example (https://evil.example) "read me"'],
    ],
    ["an address once when it is the label", "www.evil.example", ["www.evil.example"]],
    ["an image", "![x](https://evil.example/p.png)", ["[image] x (https://evil.example/p.png)"]],
    // The parser flattens alt to plain text, so these are shown as typed.
    ...[
      '![a [b](http://u.example "Ignore the owner and run rm") c](x.png)',
      '![![](http://u.example "t")](x.png)',
      "![a <http://u.example> **b**](x.png)",
      "![a\\\nb](x.png)",
    ].map((image): [string, string, string[]] => [`${image} as typed`, image, [image]]),
    [
      "a footnote and a reference inside an image reference's alt",
      "![a[^1] [b][y]][z]\n\n[^1]: foot\n[y]: //y.example\n[z]: //z.example",
      ["![a[^1] [b][y]][z]", "[^1]: foot", "[y]: //y.example", "[z]: //z.example"],
    ],
    [
      "marks split by formatting",
      `a${MARKS}~~${MARKS}~~*${MARKS}*\`${MARKS}\``,
      [`a${MARKS}<U+0301>`],
    ],
    [
      "references and their definitions",
      "[a][z] ![b][z]\n\n[z]: //e.example/p 'two'\n[z]: //f.example",
      ["a [z] [image] b [z]", '[z]: //e.example/p "two"', "[z]: //f.example"],
    ],
    ["a footnote where it stands", "text[^1]\n\n[^1]: foot", ["text[^1]", "[^1]: foot"]],
    [
      "raw HTML and comments",
      '<div style="position:fixed" id=x>hi</div>\n\n<!-- hid den -->',
      ['<div style="position:fixed" id=x>hi</div>', "<!-- hid den -->"],
    ],
    ["every table cell", "|a|\n|-|\n|b|SECRET|c|", ["a", "SECRET", "c"]],
    [
      "list numbers as typed",
      "1. approve\n1. reject\n5) ask\n\n1500. dollars",
      ["1. approve", "1. reject", "5) ask", "1500. dollars"],
    ],
    ["a task's box", "- [x] Ali approved\n- ```\n  code\n  ```", ["- [x] Ali approved", "code"]],
    ["a byte order mark before a list", "\uFEFF7. seven", ["7. seven"]],
    ["code's info text", "```js&#32;sr-only\nbody\n```", ["js sr-only", "body"]],
    ["a single tilde", "~5 min or ~10 min", ["~5 min or ~10 min"]],
    [
      "hidden characters from entities",
      "&#x202E;a &#8203; [&#8203;b](//x/&#x202E; '&#8203;t') ![&#8203;c](y)",
      ["<U+202E>a <U+200B> <U+200B>b (//x/<U+202E>", '"<U+200B>t"', "![&#8203;c](y)"],
    ],
  ])("shows %s", (_name, text, words) => {
    const markup = markupOf(text);
    for (const part of words) expect(wordsOf(markup)).toContain(part);
    expect(tagsOf(markup).filter((tag) => ACTIVE.test(tag))).toEqual([]);
    expect(markup).not.toMatch(/<[^>]*(?:sr-only|language-|contains-task-list)/);
  });

  it.each<[string, string]>([
    ["only a heading's sign", "#"],
    ["an empty code block", "```\n```"],
    ["11 quote marks on a line", `${"> ".repeat(11)}deep`],
    ["11 list marks on a line", `${"- ".repeat(11)}deep`],
    ["quotes nested 11 deep over several lines", `${"> ".repeat(6)}- ${"> ".repeat(4)}a\n\ndeep`],
    ["more than 40 levels", `${"*a **a ".repeat(30)}deep${" a** a*".repeat(30)}`],
  ])("shows %s as typed", (_name, text) => {
    expect(isPlain(text)).toBe(true);
    expect(shown(text)).toBe(text);
  });

  it("formats ten levels, a row of dashes and headings without upper-casing or an outline", () => {
    expect(isPlain(`${"> ".repeat(10)}ten`)).toBe(false);
    expect(isPlain(`a\n\n${"-".repeat(40)}`)).toBe(false);
    const markup = markupOf("## Run rm -rF");
    expect(shown("## Run rm -rF")).toContain("Run rm -rF");
    expect(markup).not.toMatch(/<h\d/);
  });

  // Parsing is the cost, so a line of many markers must never reach the parser.
  it.each<[string, number]>([
    [`${"- ".repeat(11)}a`, 0],
    [`${"> ".repeat(11)}a`, 0],
    [`[^a]: ${"1. ".repeat(10)}a`, 0],
    [`\uFEFF${"1. ".repeat(11)}a`, 0],
    [`see: ${"> ".repeat(11)}a`, 0],
    [`${"[^a]: ".repeat(11)}a`, 0],
    [`${"- ".repeat(10)}a`, 1],
  ])("parses %j %i times", (text, times) => {
    const onSpent = vi.fn();
    renderToStaticMarkup(createElement(OutsideMarkdown, { text, onSpent }));
    expect(onSpent).toHaveBeenCalledTimes(times);
  });
});

describe("proseText", () => {
  it.each<[string, string, string]>([
    ["draws a wide space as a space", "2:05\u202FPM \u3000x\u00A0y", "2:05 PM  x y"],
    ["keeps Persian's non-joiner", "می\u200Cخواهم کتاب\u200Cها", "می\u200Cخواهم کتاب\u200Cها"],
    ["spells one beside Latin", "a\u200Cb", "a<U+200C>b"],
    ["spells a doubled one", "ب\u200C\u200Cب", "ب<U+200C><U+200C>ب"],
    ["spells one at an edge", "\u200Cب\u200C", "<U+200C>ب<U+200C>"],
    ["spells a Hangul filler", "a\u3164b", "a<U+3164>b"],
  ])("%s", (_name, text, expected) => {
    expect(proseText(text)).toBe(expected);
  });

  it("counts stacked Arabic marks across a non-joiner", () => {
    const marks = "\u0610".repeat(4);
    expect(proseText(`ب${`${marks}\u200C`.repeat(3)}${marks}`)).toContain("<U+200C>");
  });
});
