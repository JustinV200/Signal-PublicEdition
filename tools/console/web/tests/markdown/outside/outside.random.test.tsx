// Random replies from fixed seeds (U42 plan 4.8): whatever markdown they are built from, every
// word and list number shows, nothing stays hidden, and nothing links, loads or is styled.
import { expect, it } from "vitest";
import { countHidden } from "../../../src/ui";
import { markupOf, tagsOf, wordsOf } from "./drawn";

const SEEDS = 400;
/** Seeds that ever failed, run again with the rest. */
const PAST_FAILURES: number[] = [];
const HIDDEN = [
  "&#x202E;",
  "&#8203;",
  "\u3164",
  "\u200C",
  "\u2028",
  "\uFE0F",
  "\u0301".repeat(9),
  "\u00A0",
  "\u202F",
  "\u3000",
  "می\u200Cخواهم",
  "שלום",
];
const MARKS = "\u0301".repeat(4);
/** Classes OutsideMarkdown itself may set (CSS modules keep the source name in them). */
const OWN_CLASS = /body|outside|heading|plain|panel|tableWrap|check/;

/** A repeatable random number source (mulberry32). */
function seeded(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** One reply and what of it must show. */
function reply(seed: number) {
  const random = seeded(seed);
  const must: string[] = [];
  const below = (n: number) => Math.floor(random() * n);
  const pick = (list: string[]) => list[below(list.length)];
  /** A word nothing else in the reply holds. */
  const word = () => {
    const made = `w${must.length}q`;
    must.push(made);
    return made;
  };
  const words = () => {
    const parts = [word(), pick([...HIDDEN, "", " ", "**", "&amp;", "~", "|", "<", "`"]), word()];
    return parts.join(pick([" ", ""]));
  };
  const list = (depth: number): string => {
    const marker = pick(["-", "*", "+", "1.", "5.", "1500.", "7)", "0."]);
    const first = word();
    must.push(`${marker} ${first}`);
    const box = pick(["", "", "[x] ", "[ ] "]);
    if (box) must[must.length - 1] = `${marker} ${box}${first}`;
    const inner =
      depth < 3 && below(3) === 0 ? `\n${list(depth + 1).replace(/^/gm, "      ")}` : "";
    return `${marker} ${box}${first} ${words()}${inner}`;
  };
  const table = () => {
    const row = () => `|${Array.from({ length: 1 + below(4) }, word).join("|")}|`;
    const head = 1 + below(3);
    const cells = `|${Array.from({ length: head }, word).join("|")}|`;
    return [cells, `|${pick(["-", ":-", "-:"])}${"|-".repeat(head - 1)}|`, row(), row()].join("\n");
  };
  const pieces: (() => string)[] = [
    words,
    () => `${"#".repeat(1 + below(6))} ${words()}`,
    () => list(0),
    () => `${"> ".repeat(1 + below(4))}${words()}`,
    () => `\`\`\`${word()} ${word()}\n${words()}\n\`\`\``,
    () => `\`${word()}${pick(HIDDEN)}\``,
    table,
    () => `[${word()}](https://${word()}.example/${pick(["", "&#x202E;"])} "${word()}")`,
    () => `![${word()}](${word()}.png "${word()}")`,
    () => {
      const [label, address] = [word(), word()];
      const form = pick(["[%]", "[%][]", "![%]"]).replace("%", label);
      return `${form}\n\n[${label}]: //${address} '${word()}'`;
    },
    () => `[${word()}][${word()}]`,
    () => {
      const label = word();
      return `${word()}[^${label}]\n\n[^${label}]: ${words()}`;
    },
    () => `<div style="x" id=${word()}>${word()}</div>`,
    () => `<a href=//${word()}>${word()}</a> <img src=${word()} onerror=x>`,
    () => `<!-- ${word()} -->`,
    // Nested alt text. `%` is a fresh word, made only for the form picked.
    () => {
      const form = pick([
        '[%](//% "%")',
        '![%](%.png "%")',
        '![](%.png "% %")',
        "**%** <http://%.example> `%`",
        "%  \n%\\\n%",
        "[%][%]",
        "%[^%] %",
      ]);
      const inner = form.replace(/%/g, word);
      const alt = below(2) ? `${word()} ${inner}` : inner;
      // The definitions turn the brackets inside into references and footnotes.
      const label = /\]\[(\w+)\]|\[\^(\w+)\]/.exec(inner);
      const name = label?.[1] ?? label?.[2] ?? "none";
      return `![${alt}](${word()}.png)\n\n[${name}]: //${word()}\n[^${name}]: ${word()}`;
    },
    // Marks on both sides of formatting: countHidden counts any stack of five.
    () => {
      const sign = pick(["~~", "*", "**", "`"]);
      return `${word()}${MARKS}${sign}${MARKS}${sign}${MARKS}${sign}${MARKS}${sign}`;
    },
    () => pick(["**", "`", "[", "](", "<", "```", "|-|", "***", "> ", "1. "]) + word(),
  ];
  const chosen = Array.from({ length: 1 + below(12) }, () => pieces[below(pieces.length)]());
  return { text: chosen.join(pick(["\n\n", "\n\n", "\n"])), must };
}

/** What `seed`'s reply gets wrong; empty when nothing. */
function faults(seed: number): string[] {
  const { text, must } = reply(seed);
  const markup = markupOf(text);
  const seen = wordsOf(markup);
  const found = must.filter((part) => !seen.includes(part)).map((part) => `lost ${part}`);
  // The non-joiners Persian keeps are the one hidden character left.
  if (countHidden(seen.replace(/می\u200Cخواهم/g, "")).hidden > 0) found.push("hidden characters");
  for (const tag of tagsOf(markup)) {
    if (/^<(?:a|img|input)[\s>/]|\s(?:href|src|style|id)=/.test(tag)) found.push(tag);
    const name = /\sclass="([^"]*)"/.exec(tag)?.[1];
    if (name?.split(" ").some((one) => !OWN_CLASS.test(one))) found.push(tag);
  }
  return found;
}

it("shows every word of random replies and nothing that acts", () => {
  const seeds = [...PAST_FAILURES, ...Array.from({ length: SEEDS }, (_, i) => i + 1)];
  for (const seed of seeds) {
    expect(faults(seed), `seed ${seed}: ${JSON.stringify(reply(seed).text)}`).toEqual([]);
  }
});
