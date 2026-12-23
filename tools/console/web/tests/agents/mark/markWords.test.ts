// The mark's words: every state but unmarked says something that starts with `!`, and a card
// gets its note whenever the asker may hold room text or isn't in the tree.
import { describe, expect, it } from "vitest";
import { cardNote, markLine } from "../../../src/agents/mark/markWords";
import type { AgentNode, RoomMark } from "../../../src/api";
import { mainTree } from "../../state/serverFixture";

const NOW = new Date(2026, 11, 21, 15, 0).getTime();
const base: RoomMark = {
  state: "marked",
  cause: "room_text",
  room: null,
  via: null,
  at: "2026-12-21 14:02:00",
};

describe("markLine", () => {
  it.each<[RoomMark, string | null]>([
    [{ state: "unmarked" }, null],
    [base, "! Given room text · today 14:02"],
    [{ ...base, cause: "agent" }, "! Given room text by another agent · today 14:02"],
    [{ ...base, at: null }, "! Given room text"],
    [{ ...base, at: "soon" }, "! Given room text"],
    [{ state: "unknown_history", at: null }, "! Signal can't tell what this conversation has read"],
    [{ state: "unsure" }, "! Marked, or Signal can't tell"],
  ])("says %j", (mark, line) => {
    expect(markLine(mark, NOW)).toBe(line);
  });
});

describe("cardNote", () => {
  const node = (mark: RoomMark): AgentNode => ({ ...(mainTree().main as AgentNode), mark });

  it.each<[string, AgentNode | null, boolean]>([
    ["unmarked", node({ state: "unmarked" }), false],
    ["marked", node(base), true],
    ["unsure", node({ state: "unsure" }), true],
    ["unknown history", node({ state: "unknown_history", at: null }), false],
    ["not in the tree", null, true],
  ])("for an asker that is %s", (_name, asker, isNoted) => {
    expect(cardNote(asker) !== null).toBe(isNoted);
  });
});
