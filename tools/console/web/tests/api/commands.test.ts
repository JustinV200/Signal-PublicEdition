// The command rows and outcomes are parsed from untrusted replies: rows that
// can't be used are dropped, and a reply is a readout or a framed send.
import { describe, expect, it } from "vitest";
import { parseCommandOutcome, parseCommandRows } from "../../src/api";

const SKILL = {
  name: "ponytail",
  description: "Lazy",
  summary: "Lazy dev.",
  summaryFromDescription: false,
  kind: "skill",
  supported: true,
  reason: "",
  aliases: [],
  source: "user",
  path: "C:\\u\\ponytail",
  unique: false,
};
const SESSION_ROW = {
  name: "clear",
  description: "",
  summary: "",
  summaryFromDescription: false,
  kind: "session",
  supported: true,
  reason: "",
  aliases: ["reset"],
  source: null,
  path: null,
  unique: true,
};

describe("parseCommandRows", () => {
  it.each([
    ["a skill row keeps every field", { commands: [SKILL] }, [SKILL]],
    [
      "a session row has no source or path and counts as unique",
      { commands: [{ name: "clear", kind: "session", supported: true, aliases: ["reset", 3] }] },
      [SESSION_ROW],
    ],
    [
      "rows with no name, an unknown kind, or (skills) no path are dropped",
      { commands: [{ kind: "session" }, { name: "x", kind: "weird" }, { ...SKILL, path: null }] },
      [],
    ],
    ["a reply that isn't a list gives no rows", "oops", []],
  ])("%s", (_label, raw, expected) => {
    expect(parseCommandRows(raw)).toEqual(expected);
  });
});

describe("parseCommandOutcome", () => {
  it.each([
    [{ text: "Cleared." }, { kind: "text", text: "Cleared." }],
    [{ id: "m-1" }, { kind: "sent", id: "m-1" }],
    [{}, null],
  ])("tells a readout from a framed send, and throws on neither: %j", (raw, expected) => {
    if (expected === null) expect(() => parseCommandOutcome(raw)).toThrow("unexpected reply");
    else expect(parseCommandOutcome(raw)).toEqual(expected);
  });
});
