// What the box means as a command: the draft after a pick, the body Send posts
// (the picked source only while the name is unchanged) and the binding line.
import { describe, expect, it } from "vitest";
import { bindingWords } from "../../../../src/shell/home/composer/items/sourceWords";
import {
  bindingFor,
  commandRequest,
  draftAfterPick,
  draftMessage,
  isPickLive,
} from "../../../../src/shell/home/composer/send/slashDraft";
import { ROWS } from "./fixture";

const yours = ROWS.find((row) => row.name === "ponytail" && row.source === "user")!;
const binding = bindingFor(yours, ROWS)!;
const picked = { row: yours, line: null };
const AGENT = "main-0001";

describe("draftAfterPick", () => {
  it.each([
    ["", "/ponytail "],
    ["/po", "/ponytail "],
    ["/review ", "/ponytail "],
    ["summarise this", "/ponytail summarise this"],
    ["/ponytail now", "/ponytail now"],
  ])("%j becomes %j", (draft, expected) => {
    expect(draftAfterPick(draft, "ponytail")).toBe(expected);
  });
});

describe("commandRequest", () => {
  it.each([
    ["/ponytail go", picked, { agent: AGENT, name: "ponytail", args: "go", source: yours.path }],
    ["/ponytails go", picked, { agent: AGENT, name: "ponytails", args: "go" }],
    ["/review x", null, { agent: AGENT, name: "review", args: "x" }],
    ["/model opus", null, { agent: AGENT, name: "model", args: "opus" }],
    ["hello", null, null],
    ["/etc/hosts broke", null, null],
    ["// hi", null, null],
  ])("%j gives %j", (draft, pick, expected) => {
    const message = draftMessage(draft, pick, false);
    expect(message.kind === "command" ? commandRequest(message, AGENT) : null).toEqual(expected);
  });

  it("a pick is dropped once the name changes", () => {
    expect(isPickLive("/ponytail go", picked)).toBe(true);
    expect(isPickLive("/ponytai go", picked)).toBe(false);
    expect(draftMessage("/review x", picked, false)).toMatchObject({ row: null });
  });
});

describe("bindingWords", () => {
  it("says which one runs and which it isn't", () => {
    expect(bindingWords(binding)).toBe(`Runs Yours: ponytail (${yours.path}), not the Signal one.`);
    const plugin = bindingFor(
      ROWS.find((row) => row.name === "security-review")!,
      ROWS,
    )!;
    expect(bindingWords(plugin)).toContain("Runs Plugin: claude-code: security-review");
    expect(bindingWords({ ...binding, name: "clear", otherSources: [] })).toContain(
      "not the /clear command.",
    );
  });
});
