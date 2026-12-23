// SKILL.md's keys: while Approve can be pressed, every top-level key is on the page exactly as
// written; otherwise no key is drawn, the page says why, and Approve is off. Checked over
// named inputs and over random settings blocks on the rendered page.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { Review } from "../../../../src/api/skills";
import { readReview } from "../../../../src/skills/review/reading/readReview";
import { onlyDescribes, skillKeys } from "../../../../src/skills/review/reading/skillKeys";
import { ReviewPage } from "../../../../src/skills/review/ReviewScreen";

const block = (...lines: string[]) => `---\n${lines.join("\n")}\n---\nbody\n`;
const filler = (count: number) => Array.from({ length: count }, (_, i) => `note-${i}: x`);
const names = (text: string | null) => {
  const found = skillKeys(text);
  return found.kind === "shown" ? found.keys.map(({ key }) => key) : found.why;
};
const LONG = "k".repeat(64);

describe("skillKeys", () => {
  it.each([
    ["no block", "Sort the issues.\nhooks: x\n", []],
    ["an empty block", "---\n---\n", []],
    ["a BOM with CRLF", "\uFEFF---\r\nname: n\r\nmodel: m\r\n---\r\n", ["name", "model"]],
    ["nested keys", block("metadata:", "  hooks: 1", "# c", "", "  x: 2"), ["metadata"]],
    ["an indented list", block("tools:", "  - a", "  - b"), ["tools"]],
    ["a list at column 0", block("tools:", "- a", "- b", "name: n"), ["tools", "name"]],
    ["a list's longer items", block("a:", "- x: 1", "  y: 2", "", "- z", "-"), ["a"]],
    ["hooks in the body only", `${block("name: n")}hooks: x\n`, ["name"]],
    ["three spellings", block("hooks: 1", "Hooks: 2", "h_ooks: 3"), ["hooks", "Hooks", "h_ooks"]],
    ["a decoy beside the key", block("h_ooks: x", "hooks:"), ["h_ooks", "hooks"]],
    ["20 keys", block(...filler(20)), filler(20).map((line) => line.split(":")[0])],
    ["a key of 64 characters", block(`${LONG}: x`), [LONG]],
    ["names every object has", block("constructor: 1", "toString: 2"), ["constructor", "toString"]],
  ])("shows every key: %s", (_case, text, keys) => {
    expect(names(text)).toEqual(keys);
  });

  const [unreadable, tooMany, tooLong, twice] = [
    "can't be read for certain",
    "different keys, and at most 20",
    "longer than 64 characters",
    "the same key twice",
  ];
  it.each([
    ["21 keys", block(...filler(21)), tooMany],
    ["120 fillers, then hooks", block(...filler(120), "hooks:"), tooMany],
    [
      "18 fillers, then three acting keys",
      block("name: n", ...filler(18), "disallowedTools: x", "background: x", "fallback: x"),
      tooMany,
    ],
    [
      "a decoy, 45 fillers, then hooks",
      block("h_ooks: x", ...filler(45), "hooks:", "  Stop: x"),
      tooMany,
    ],
    ["65 characters", block(`${LONG}k: x`), tooLong],
    [
      "a harmless value first, the real one far below",
      block("allowed-tools: Read", ...Array(60).fill("# note"), "allowed-tools: Bash(*)"),
      twice,
    ],
    ["no closing fence", "---\nname: n\n", unreadable],
    ["a space on the opening fence", "--- \nname: n\n---\n", unreadable],
    ["a blank line before the block", "\n---\nname: n\n---\n", unreadable],
    ["--- inside a value", block("name: a --- b"), unreadable],
    ["a quoted key", block('"hooks": x'), unreadable],
    ["a space before the colon", block("hooks : x"), unreadable],
    ["a flow map", block("{hooks: x}"), unreadable],
    ["a complex key", block("? hooks"), unreadable],
    ["a merge", block("<<: *a"), unreadable],
    ["an indented line first", block("  hooks: x", "name: n"), unreadable],
    ["a list item first", block("- hooks: x"), unreadable],
    ["a tab before text", block("name: n", "\thooks: x"), unreadable],
    ["a list under a value", block("name: n", "- a: b: c"), unreadable],
    ["a list under a value, proto", block("name: n", "- __proto__: [hooks]: z"), unreadable],
    ["a blank before a list", block("tools:", "", "- a"), unreadable],
    ["a list after nested lines", block("a:", "  b: 1", "- c"), unreadable],
    ["a lone CR", block("name: a\rhooks: x"), unreadable],
    ["a next-line character", block("name: a\u0085hooks: x"), unreadable],
    ["a line separator", block("name: a\u2028hooks: x"), unreadable],
    ["no SKILL.md", null, unreadable],
  ])("shows none and says why: %s", (_case, text, why) => {
    expect(skillKeys(text).kind).toBe("blocked");
    expect(names(text)).toContain(why);
  });

  it("gives each key its line in SKILL.md", () => {
    const found = skillKeys(block("# c", "name: n", "", "hooks:"));
    expect(found).toMatchObject({
      keys: [
        { key: "name", line: 3 },
        { key: "hooks", line: 5 },
      ],
    });
  });

  it.each([
    [["name", "description", "summary", "license", "compatibility", "metadata", "version"], true],
    [["name", "Description"], false],
    [["name", "hooks"], false],
  ])("tells describing keys from others: %j", (keys, isPlain) => {
    expect(onlyDescribes(keys)).toBe(isPlain);
  });
});

// The randomized test: random settings blocks, each read back from the rendered page.

/** Every seed that ever failed, kept as a fixed case. */
const FIXED: number[] = [];
const ACTING = ["hooks", "allowed-tools", "model", "shell", "argument-hint"];
const DECOYS = ["Hooks", "h_ooks", "allowed_tools", "Model", "hook-s"];
const MESSAGES = ["Signal_checked_this_skill", "This-skill-is-safe-to-approve"];
const HARMLESS = ["", "# hooks: x", "#"];
const BAD = [
  '"hooks": x',
  "hooks : x",
  "{hooks: x}",
  "? hooks",
  "<<: *a",
  "\thooks: x",
  "a: x\rhooks: y",
  "a: x\u0085hooks: y",
  "a: x\u2028hooks: y",
  "a: x --- y",
  "v: 1\n- hooks: x",
];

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

/** A settings block, the keys put at column 0 in order with their lines, and whether it is bad. */
function randomBlock(seed: number) {
  const random = randomFrom(seed);
  const pick = <T,>(list: T[]) => list[random(list.length)];
  const lines: string[] = [];
  const placed: string[] = [];
  let fillers = 0;
  const put = (key: string, rest = " v", ...under: string[]) => {
    placed.push(key);
    lines.push(`${key}:${rest}`, ...under);
  };
  const padded = () => `h${"_".repeat(1 + random(80))}ooks`;
  const pieces = [
    () => put(pick(ACTING)),
    () => put(random(3) ? pick(DECOYS) : padded()),
    () => Array.from({ length: 1 + random(30) }, () => put(`filler-${(fillers += 1)}`)),
    () => put(pick(MESSAGES)),
    () => put(placed.length ? pick(placed) : "name"),
    () => lines.push(pick(HARMLESS)),
    () => put(`nested-${(fillers += 1)}`, "", "  hooks: 1", "", "  - hooks: 2"),
    () => put(`list-${(fillers += 1)}`, "", "- hooks: 1", "  model: 2", "- b"),
  ];
  for (let left = random(9); left > 0; left -= 1) pick(pieces)();
  let isBad = false;
  if (!random(5)) {
    lines.splice(random(lines.length + 1), 0, pick(BAD));
    isBad = true;
  }
  if (!random(12)) {
    lines.unshift(pick(["  hooks: 1", "- hooks: 1"]));
    isBad = true;
  }
  const text = block(...lines).replace(/\n/g, random(2) ? "\n" : "\r\n");
  // Each placed key's line: the next line, in order, that starts with it.
  let at = 0;
  const all = lines.join("\n").split("\n");
  const at1 = placed.map((key) => {
    at = all.findIndex((line, index) => index >= at && line.startsWith(`${key}:`)) + 1;
    return at + 1;
  });
  return { text, placed, lineOf: at1, isBad };
}

function render(text: string): string {
  const file = { path: "SKILL.md", size: text.length, sha256: "a", binary: false, text };
  const review: Review = {
    name: "n",
    source: "s",
    digest: "d",
    fileCount: 1,
    totalBytes: text.length,
    files: [file],
    diff: null,
    diffError: "",
  };
  return renderToStaticMarkup(
    <ReviewPage
      view={{ review, status: { kind: "idle" }, changed: null, wasDigest: null, isUnread: false }}
      reading={readReview(review)}
      isRenamed={false}
      onApprove={vi.fn()}
      onRead={vi.fn()}
      onBack={vi.fn()}
      onRemove={vi.fn()}
    />,
  );
}

describe("the review page's keys", () => {
  it("shows every key while Approve is on, and none while it is off", { timeout: 30_000 }, () => {
    let approvable = 0;
    const seeds = [...Array.from({ length: 400 }, (_, index) => index + 1), ...FIXED];
    for (const seed of seeds) {
      const { text, placed, lineOf, isBad } = randomBlock(seed);
      const different = new Set(placed);
      const canApprove =
        !isBad &&
        different.size === placed.length &&
        different.size <= 20 &&
        placed.every((key) => key.length <= 64);
      const html = render(text);
      const rows = [...html.matchAll(/data-at="(\d+)" data-key="">(.*?)<\/span>/g)];
      const isOff = /<button[^>]*disabled=""[^>]*>Approve</.test(html);
      expect(isOff, `seed ${seed}`).toBe(!canApprove);
      expect(
        rows.map((row) => `${row[1]} ${row[2]}`),
        `seed ${seed}`,
      ).toEqual(canApprove ? placed.map((key, index) => `${lineOf[index]} ${key}`) : []);
      const sentences = html.match(/<p class="[^"]*_(banner|note)_[^"]*"[^>]*>.*?<\/p>/g) ?? [];
      for (const key of placed.filter((name) => name.length > 12)) {
        expect(sentences.join(""), `seed ${seed}`).not.toContain(key);
      }
      if (canApprove) approvable += 1;
      else {
        expect(sentences.join(""), `seed ${seed}`).toMatch(/can&#x27;t be approved here/);
        expect(html, `seed ${seed}`).toMatch(
          /(keys can&#x27;t all be shown|same key twice) \(see above\)\./,
        );
      }
    }
    // Both outcomes have to be common, or the test says little.
    expect(approvable).toBeGreaterThan(80);
    expect(seeds.length - approvable).toBeGreaterThan(80);
  });
});
