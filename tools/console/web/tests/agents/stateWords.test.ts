// A waiting agent's look, and the inactive look: words and a clock shape (never colour alone), only for an inactive manager.
import { describe, expect, it } from "vitest";
import type { AgentNode } from "../../src/api";
import { activityLook, agentLook, errorWords } from "../../src/agents/stateWords";
import { mainTree } from "../state/serverFixture";

const NOW = new Date(2026, 11, 20, 15, 0).getTime();
const base = mainTree().main as AgentNode;
const node = (fields: Partial<AgentNode>): AgentNode => ({ ...base, ...fields });

describe("agentLook", () => {
  it("a waiting agent says so, whatever its last turn ended as", () => {
    const words = (["idle", "error"] as const).map(
      (state) => agentLook(node({ state, waitsTurn: true })).word,
    );
    expect(words).toEqual(["waiting for a turn", "waiting for a turn"]);
    expect(agentLook(node({ state: "idle" })).word).toBe("idle");
    expect(agentLook(null).word).toBe("stopped");
  });
});

describe("errorWords", () => {
  // The daemon's words: sessions daemon/session/errors.py.
  const DOUBT =
    "It may already have got its first message, so Signal won't send it again by itself.";

  it.each([
    ["a failed job", "boom.", "Error: boom. Restart makes a new worktree."],
    ["a job in doubt", DOUBT, `Error: ${DOUBT}`],
  ])("words %s", (_name, error, line) => {
    expect(errorWords(node({ role: "manager", error }))).toBe(line);
  });
});

describe("activityLook", () => {
  it.each([
    ["today", "2026-12-20 09:12:05", "inactive · idle since today 09:12"],
    ["yesterday", "2026-12-19 16:40:00", "inactive · idle since yesterday 16:40"],
    ["no time known", null, "inactive"],
  ])(
    "an inactive manager idle since %s says it in words with a clock",
    (_when, idleSince, word) => {
      expect(activityLook(node({ activity: "inactive", idleSince }), NOW)).toEqual({
        word,
        shape: "clock",
        tone: "quiet",
      });
    },
  );

  it.each([["active"], [null]] as const)("%s gets no look of its own", (activity) => {
    expect(activityLook(node({ activity }), NOW)).toBeNull();
  });
});
