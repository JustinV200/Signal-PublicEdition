// A failed agent's context lets another agent look into it; a private job's, or one of an agent that
// may have read a room's text, holds none of its words.
import { describe, expect, it } from "vitest";
import { agentContext, subagentContext } from "../../src/agents";
import type { AgentNode, SubagentNode } from "../../src/api";
import { contextText } from "../../src/context";
import { mainTree } from "../state/serverFixture";

const AT = { now: new Date(0), folder: null };
const WORDS = "Zanzibar";
const SUB: SubagentNode = {
  id: `toolu_${WORDS}`,
  kind: `${WORDS} kind`,
  description: `${WORDS} description`,
  state: "failed",
  progress: `${WORDS} progress`,
  model: "sonnet",
  modelLabel: "Sonnet",
};
const FAILED: AgentNode = {
  ...(mainTree().main as AgentNode),
  id: "s-1a2b3c4d",
  role: "manager",
  name: `${WORDS} name`,
  state: "error",
  task: `${WORDS} task`,
  branch: `${WORDS}-branch`,
  error: `${WORDS} error`,
  subagents: [SUB],
};

describe("an agent's context", () => {
  it("has the error, the status command and where the transcript is", () => {
    const text = contextText(agentContext(FAILED, { next: "ask", worktree: "/w/x" }), AT);
    expect(text).toContain("# An agent in Signal that failed");
    expect(text).toContain(`| ${WORDS} error`);
    expect(text).toContain("sessions status --last 10 s-1a2b3c4d");
    expect(text).toContain("~/.claude/projects/");
  });

  it.each<[string, Partial<AgentNode>]>([
    ["This is a private job", { isPrivate: true }],
    ["text from a shared room", { mark: { state: "unsure" } }],
  ])("holds none of its words, its subagents' included: %s", (why, extra) => {
    const node = { ...FAILED, ...extra };
    const extras = { next: WORDS, worktree: WORDS };
    for (const info of [agentContext(node, extras), subagentContext(node, SUB)]) {
      const text = contextText(info, AT);
      expect(text).not.toContain(WORDS);
      expect(text).not.toContain("sessions status");
      expect(text).toContain(why);
    }
  });
});
