// The inputs that once held the parser for up to 40 s (.scratch/U42-attack.md, finding 3).
import { expect, it } from "vitest";
import { markupOf } from "./drawn";

const LIMIT_MS = 2000;

const repeated = (unit: string) => (length: number) =>
  unit.repeat(Math.ceil(length / unit.length)).slice(0, length);

/** A list nested one level per line. */
const staircase = (length: number) => {
  let text = "";
  for (let level = 0; text.length < length; level += 1) text += `${" ".repeat(level * 2)}- a\n`;
  return text.slice(0, length);
};

/** A 200-column table followed by lines of one pipe. */
const wideTable = (length: number) =>
  `|${"a|".repeat(200)}\n|${"-|".repeat(200)}\n${"|\n".repeat(length)}`.slice(0, length);

type Build = (length: number) => string;

const UNITS = [
  "- ",
  "1. ",
  ">",
  "* > ",
  "]",
  "*_",
  "**a*",
  "[a](",
  "[a][",
  "`a``",
  "- a\n",
  "a\n=\n",
];
const INPUTS: [string, Build][] = [
  ...UNITS.map((unit): [string, Build] => [JSON.stringify(unit), repeated(unit)]),
  ["a list nested one level per line", staircase],
  ["a wide table and lines of one pipe", wideTable],
  // What can stand before the markers on their line, and markers that are footnotes.
  ...["[^a]: ", "\uFEFF", "x "].flatMap((prefix) =>
    ["- ", "1. ", "> "].map((unit): [string, Build] => [
      JSON.stringify(prefix + unit),
      (length) => prefix + repeated(unit)(length - prefix.length),
    ]),
  ),
  ["footnote definitions in a row", repeated("[^a]: ")],
  ["10 markers to a line", repeated(`${"- ".repeat(10)}a\n`)],
  ["unclosed footnote labels", repeated("[^")],
];

/** The better of two tries, so one busy moment on a shared PC doesn't fail the run. */
function fastest(text: string): number {
  const tries = [0, 1].map(() => {
    const start = performance.now();
    markupOf(text);
    return performance.now() - start;
  });
  return Math.min(...tries);
}

it.each(INPUTS)("draws %s in under 2 s", { timeout: 20_000 }, (_name, build) => {
  for (const length of [4000, 8000]) {
    expect(fastest(build(length)), `${length} characters`).toBeLessThan(LIMIT_MS);
  }
});
