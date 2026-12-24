// The words Home asks before closing: what stops, what stays on disk and on its branch, and what
// a failed check or a pinned manager changes.
import { describe, expect, it } from "vitest";
import type { CloseCheck } from "../../../../../src/api";
import {
  closeAllQuestion,
  closeQuestion,
  closeResultWords,
} from "../../../../../src/shell/home/tree/close/closeWords";

const check = (fields: Partial<CloseCheck> = {}): CloseCheck => ({
  name: "Weekly plan",
  pinned: false,
  subagentsRunning: 0,
  waits: 0,
  hasWorktree: true,
  uncommitted: false,
  unlandedCommits: 0,
  branch: "mgr/weekly",
  target: "main",
  ...fields,
});

describe("closeQuestion", () => {
  it.each([
    [
      "nothing running",
      check(),
      "Stop Weekly plan? Uncommitted work in its worktree stays on disk.",
    ],
    [
      "one subagent",
      check({ subagentsRunning: 1 }),
      "Stop Weekly plan and its 1 subagent? Uncommitted work in its worktree stays on disk.",
    ],
    [
      "three subagents, unlanded commits, waits",
      check({ subagentsRunning: 3, unlandedCommits: 2, waits: 2 }),
      "Stop Weekly plan and its 3 subagents? Uncommitted work in its worktree stays on disk. mgr/weekly has 2 commits not landed on main; they stay on the branch. Its 2 open waits end.",
    ],
    ["no worktree", check({ hasWorktree: false }), "Stop Weekly plan?"],
    [
      "the check failed",
      null,
      "Stop Weekly plan? I couldn't check its worktree for unlanded commits.",
    ],
  ])("%s", (_name, found, words) => {
    expect(closeQuestion(found, "Weekly plan")).toBe(words);
  });
});

describe("a named manager's close", () => {
  it("says the close ends its lasting chat", () => {
    const ends = "This ends its chat. Opening it again from Settings starts a new one.";
    expect(closeQuestion(check({ hasWorktree: false }), "Shop", true)).toBe(`Stop Shop? ${ends}`);
    expect(closeQuestion(check({ hasWorktree: false }), "Shop")).not.toContain(ends);
    expect(closeAllQuestion([check({ name: "Shop" })], [], 0, ["Shop"])).toContain(
      "Closing Shop ends its chat.",
    );
  });
});

describe("closeAllQuestion", () => {
  it("counts, names who has unlanded work, and says which pinned ones stay", () => {
    const checks = [
      check({ name: "Job hunt", unlandedCommits: 2, waits: 1 }),
      check({ name: "B", unlandedCommits: 1 }),
      check({ name: "C", unlandedCommits: 1 }),
      check({ name: "D", unlandedCommits: 1 }),
      check({ name: "E", unlandedCommits: 1 }),
    ];
    expect(closeAllQuestion(checks, ["Brief tidy"], 1)).toBe(
      "Close 5 inactive managers? Uncommitted work in their worktrees stays on disk. " +
        "Job hunt has 2 commits not landed; they stay on its branch. " +
        "B has 1 commit not landed; it stays on its branch. " +
        "C has 1 commit not landed; it stays on its branch. 2 more have unlanded commits. " +
        "Their 1 open wait ends. I couldn't check 1 worktree for unlanded commits. " +
        "Pinned managers stay: Brief tidy.",
    );
  });

  it("names the one manager when there is just one", () => {
    expect(closeAllQuestion([check({ hasWorktree: false })], [])).toBe("Close Weekly plan?");
  });
});

describe("closeResultWords", () => {
  it("says who was closed and who was kept, without doubling a full stop", () => {
    expect(closeResultWords(3, [{ name: "Weekly plan", reason: "it's active again." }])).toBe(
      "Closed 3 managers. Kept Weekly plan: it's active again.",
    );
  });
});
