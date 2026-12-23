// The rules model's pure parts: the host and origin checks, the headline words, the mode switch
// and the parser that reads the tool's JSON (untrusted).
import { describe, expect, it } from "vitest";
import {
  changeCount,
  parseRulesRead,
  toWire,
  withGate,
  withMode,
} from "../../../../src/toolpages/desk/browser/rules/model/rulesModel";
import type { Rules } from "../../../../src/toolpages/desk/browser/rules/model/rulesModel";
import {
  hostPatternProblem,
  originProblem,
} from "../../../../src/toolpages/desk/browser/rules/model/rulesProblems";
import { headlineWords } from "../../../../src/toolpages/desk/browser/rules/model/rulesWords";

const rules = (extra: Partial<Rules> = {}): Rules => ({
  allow: ["github.com"],
  deny: ["*.doubleclick.net"],
  isAllowAll: false,
  alwaysConfirm: ["purchase", "send", "delete"],
  patterns: [],
  confirmTimeoutS: 120,
  noConfirmOrigins: [],
  ...extra,
});
const sites = (n: number) => Array.from({ length: n }, (_, i) => `site${i}.com`);

describe("site and chat-address checks", () => {
  it.each([
    ["Example.COM", false],
    ["*.github.com", false],
    ["bücher.de", false],
    ["https://x.com", true],
    ["**.x.com", true],
    ["x.com/a", true],
    ["x.com:443", true],
    ["*.", true],
    ["", true],
    ["a b.com", true],
  ])("host %j refused: %s", (text, isRefused) => {
    expect(hostPatternProblem(text, []) !== null).toBe(isRefused);
  });

  it("refuses a duplicate in words", () => {
    expect(hostPatternProblem("GitHub.com", ["github.com"])).toBe("already in the list");
  });

  it.each([
    ["https://Chat.Example.com/", false],
    ["http://localhost:3000", false],
    ["ftp://x.com", true],
    ["https://x.com/path", true],
    ["https://u@x.com", true],
    ["https://x.com?q", true],
    ["x.com", true],
  ])("origin %j refused: %s", (text, isRefused) => {
    expect(originProblem(text, []) !== null).toBe(isRefused);
  });
});

describe("headline and drafts", () => {
  it.each([
    [rules({ allow: [] }), "Browser can open: nothing yet"],
    [rules({ allow: sites(1) }), "Browser can open: only 1 allowed site"],
    [rules({ allow: sites(14) }), "Browser can open: only 14 allowed sites"],
    [rules({ isAllowAll: true, deny: [] }), "Browser can open: every site"],
    [rules({ isAllowAll: true, deny: sites(2) }), "Browser can open: every site except 2 blocked"],
  ])("headline %#", (given, words) => {
    expect(headlineWords(given)).toBe(words);
  });

  it("the mode switch changes only allow_all", () => {
    const before = rules({ allow: sites(3), deny: sites(2) });
    const after = withMode(before, true);
    expect(toWire(after)).toEqual({ ...toWire(before), allow_all: true });
    expect(changeCount(before, after)).toBe(1);
  });

  it("gates keep the tool's order", () => {
    expect(withGate(rules({ alwaysConfirm: ["delete"] }), "purchase", true).alwaysConfirm).toEqual([
      "purchase",
      "delete",
    ]);
  });
});

describe("parseRulesRead", () => {
  it("is null for junk and drops non-text list items", () => {
    expect(parseRulesRead("nope")).toBeNull();
    expect(parseRulesRead({ profile: "other" })).toBeNull();
    const read = parseRulesRead({
      profile: "jobs",
      editable: true,
      rules: { allow: ["a.com", 7, null], deny: "x", allow_all: true, confirm_timeout_s: "soon" },
      pending: [{ words: "Allow site: b.com", looser: true }, { words: 3 }],
    });
    expect(read?.rules?.allow).toEqual(["a.com"]);
    expect(read?.rules?.deny).toEqual([]);
    expect(read?.rules?.confirmTimeoutS).toBe(120);
    expect(read?.pending).toEqual([{ words: "Allow site: b.com", isLooser: true }]);
  });
});
