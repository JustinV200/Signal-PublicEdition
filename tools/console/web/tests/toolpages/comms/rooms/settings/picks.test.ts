// The tool picks: what a row says, which sets open no dialog, and what a removal leaves on.
import { describe, expect, it } from "vitest";
import {
  isQuiet,
  NO_TOOLS,
  pickRows,
  stillOn,
} from "../../../../../src/toolpages/comms/rooms/settings/access/picks";

const tools = { builtin: ["Read", "Agent", "Shell"], servers: ["mail"] };
const access = (toolPicks: string[], fullAuto = false) => ({
  toolPicks,
  fullAuto,
  contribute: null,
  contributing: null,
});

describe("tool picks", () => {
  it("lists the strongest first and keeps every held pick untickable", () => {
    const rows = pickRows(tools, ["mcp__mail__send", "mcp__gone__*"]);
    expect(rows.map((r) => r.pick)).toEqual([
      "Agent",
      "Shell",
      "Read",
      "mcp__mail__*",
      "mcp__mail__send",
      "mcp__gone__*",
    ]);
    expect(rows[1]?.note).toContain("anything on this PC");
    expect(rows[4]?.note).toBeNull();
    expect(rows[5]?.note).toBe("not on this PC any more");
    expect(pickRows(null, ["Shell"]).map((r) => r.pick)).toEqual(["Shell"]);
  });

  it.each([
    [["Read", "Edit", "WebSearch"], true],
    [["Read", "Shell"], false],
    [["WebFetch"], false],
    [["mcp__mail__*"], false],
  ])("%j opens no dialog: %s", (picks, quiet) => expect(isQuiet(picks)).toBe(quiet));

  it.each([
    [access([], true), ["Read"], "full auto is on"],
    [access(["mcp__mail__*"]), ["mcp__mail__send"], "every tool of mail is still allowed"],
    [access([]), ["Read"], NO_TOOLS],
  ])("never says it can't be used while it can", (after, removed, words) => {
    const said = stillOn(after, removed)
      .map((each) => each.words)
      .join(" ");
    expect(said).toContain(words);
    if (words !== NO_TOOLS) expect(said).not.toContain(NO_TOOLS);
  });
});
