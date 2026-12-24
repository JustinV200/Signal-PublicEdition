// The sessions page works a manager's task status out of its live tree node the way the
// daemon's `derive_tasks` does, groups the managers in a fixed order and words the tab.
import { describe, expect, it } from "vitest";
import type { AgentNode, Approval } from "../../../../src/api";
import type { AppState } from "../../../../src/state";
import type { EventsData } from "../../../../src/toolpages/frame";
import {
  deriveTask,
  groupTasks,
  sessionsTabWords,
  summaryLine,
} from "../../../../src/toolpages/agents/sessions/deriveTask";
import type { AgentDetails } from "../../../../src/toolpages/agents/sessions/parse";

function node(id: string, extra: Partial<AgentNode> = {}): AgentNode {
  return {
    id,
    role: "manager",
    name: id,
    state: "idle",
    isLive: true,
    model: null,
    source: null,
    modelLabel: null,
    modelWhy: null,
    named: null,
    modelSwitch: null,
    costUsd: 0,
    ctxPct: null,
    progressPct: null,
    task: "",
    branch: null,
    error: "",
    queuedCount: 0,
    waitsTurn: false,
    activity: null,
    idleSince: null,
    pinned: false,
    unread: 0,
    mark: { state: "unmarked" },
    needsOwnerAt: null,
    subagents: [],
    ...extra,
  };
}

const CARD = { id: "a1", agent: "m-card", tool: "Bash" } as Approval;
const PENDING: AgentDetails = {
  worktree: null,
  worktreeFolder: null,
  nextStep: "",
  pendingApproval: "git push",
  updatedAt: null,
};

describe("deriveTask", () => {
  it.each([
    ["an approval card", node("m-card"), [CARD], null, "needs_you", "Approve or deny: Bash"],
    [
      "a card for an mcp tool",
      node("m-card"),
      [{ ...CARD, tool: "mcp__mail__send" } as Approval],
      null,
      "needs_you",
      "Approve or deny: Mail: send",
    ],
    [
      "details with a pending approval",
      node("m"),
      [],
      PENDING,
      "needs_you",
      "Approve or deny: git push",
    ],
    ["asking", node("m", { state: "asking" }), [], null, "needs_you", "Answer its question"],
    [
      "an error",
      node("m", { state: "error", error: "boom" }),
      [],
      null,
      "needs_you",
      "Failed, look at it: boom",
    ],
    ["100% while working", node("m", { state: "working", progressPct: 100 }), [], null, "done", ""],
    ["working", node("m", { state: "working" }), [], null, "building", ""],
    ["idle", node("m", { state: "idle" }), [], null, "review", ""],
    ["stopped", node("m", { state: "stopped" }), [], null, "queued", ""],
    ["waiting for a turn", node("m", { waitsTurn: true }), [], null, "queued", ""],
    [
      "waiting for a turn at 100%",
      node("m", { waitsTurn: true, progressPct: 100 }),
      [],
      null,
      "queued",
      "",
    ],
    [
      "waiting for a turn after a failed one",
      node("m", { waitsTurn: true, state: "error", error: "boom" }),
      [],
      null,
      "queued",
      "",
    ],
  ] as const)("%s", (_, agent, approvals, details, status, you) => {
    const task = deriveTask(agent, approvals, details);
    expect([task.status, task.you]).toEqual([status, you]);
  });

  it("uses the next step, else the agent's task", () => {
    const withTask = node("m", { task: "build it" });
    expect(deriveTask(withTask, [], null).next).toBe("build it");
    expect(deriveTask(withTask, [], { ...PENDING, nextStep: "test it" }).next).toBe("test it");
  });
});

describe("groups and tab words", () => {
  const tree = {
    main: null,
    managers: [
      node("done", { progressPct: 100 }),
      node("work-1", { state: "working" }),
      node("work-2", { state: "working" }),
      node("m-card"),
    ],
  };

  it("groups in order, drops empty groups and words the summary", () => {
    const groups = groupTasks(tree, [CARD], new Map());
    expect(groups.map((group) => group.status)).toEqual(["needs_you", "building", "done"]);
    expect(summaryLine(groups)).toBe("1 needs you · 2 working · 1 done");
  });

  it.each([
    ["needs you wins", tree, [CARD], "1 needs you"],
    ["then working", tree, [], "2 working"],
    ["no managers", { main: null, managers: [] }, [], ""],
    ["no tree", null, [], ""],
  ] as const)("tab words: %s", (_, agentTree, approvals, words) => {
    const app = { agents: { tree: agentTree, approvals } } as unknown as AppState;
    const data: EventsData = { app, read: null };
    // `m-card` is idle, so without its card it is a review row and "2 working" leads.
    expect(sessionsTabWords(data)).toBe(words);
  });
});
