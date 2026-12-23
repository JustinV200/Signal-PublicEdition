// The Scheduler's sections, tool groups, summaries and group-button plan (G1).
import { describe, expect, it } from "vitest";
import {
  groupOpenState,
  groupPlan,
  groupRemoveQuestion,
  groupRows,
  groupTitle,
  NO_PAUSE_REASON,
  NO_REMOVE_REASON,
  summarizeGroup,
} from "../../../../src/toolpages/schedule/scheduler/data/groups";
import type { ToolGroup } from "../../../../src/toolpages/schedule/scheduler/data/groups";
import type {
  ErrorRow,
  ScheduleRow,
} from "../../../../src/toolpages/schedule/scheduler/data/types";
import { at, makeRow } from "./fixture";

const toolRow = (tool: string, id: string, extra: Partial<ScheduleRow> = {}) =>
  makeRow({
    source: "tool",
    key: `tool:${tool}:${id}`,
    id,
    tool,
    sourceLabel: "Trading desk",
    name: id,
    item: null,
    itemId: null,
    ...extra,
  });
const setupRow = (tool: string, extra: Partial<ScheduleRow> = {}) =>
  makeRow({
    source: "setup",
    key: `setup:${tool}`,
    id: tool,
    tool,
    sourceLabel: "Setup",
    name: `Signal ${tool} task`,
    item: null,
    itemId: null,
    ...extra,
  });
const errorRow: ErrorRow = {
  kind: "error",
  key: "error:tool:x",
  source: "tool",
  sourceLabel: "X",
  error: "couldn't be read",
};
const groupOf = (...parts: ScheduleRow[]): ToolGroup => {
  const tool = parts[0]?.tool ?? "x";
  return {
    kind: "group",
    key: `group:${tool}`,
    tool,
    title: groupTitle(parts),
    parts,
    summary: summarizeGroup(parts),
  };
};

describe("groupRows", () => {
  const lone = toolRow("x", "a", { tool: null });
  const mixed = () => {
    const [wake, bell, report] = ["wake", "bell", "report"].map((id) =>
      toolRow("trading-desk", id),
    );
    const daemon = setupRow("trading-desk");
    const digest = setupRow("mail-digest", { name: "Signal mail digest" });
    const mine = makeRow();
    const wait = makeRow({ source: "agent", key: "wait:w-1" });
    return { rows: [wake!, mine, bell!, wait, daemon, digest, errorRow, report!], mine };
  };
  it.each([
    [
      "puts rows in sections and folds each tool into one group",
      mixed().rows,
      ["yours", "waits", "tools"],
    ],
    ["keeps a tool row with no tool plain and drops empty sections", [lone], ["tools"]],
  ])("%s", (_name, rows, ids) => {
    const sections = groupRows(rows);
    expect(sections.map((s) => s.id)).toEqual(ids);
    const tools = sections[sections.length - 1]!.entries;
    if (rows.length === 1) return expect(tools).toEqual([lone]);
    const keys = (tools[0] as ToolGroup).parts.map((p) => p.key);
    expect(keys).toEqual([
      "tool:trading-desk:wake",
      "tool:trading-desk:bell",
      "setup:trading-desk",
      "tool:trading-desk:report",
    ]);
    expect((tools[1] as ToolGroup).title).toBe("Mail digest");
    expect(tools[2]).toBe(errorRow);
  });
});

describe("groupTitle", () => {
  it.each([
    [
      "a tool part gives its label",
      [toolRow("trading-desk", "a"), setupRow("trading-desk")],
      "Trading desk",
    ],
    [
      "setup only drops Signal and capitalizes",
      [setupRow("whiteboard", { name: "Signal whiteboard TODO sync" })],
      "Whiteboard TODO sync",
    ],
    [
      "setup only uses the tool's name",
      [
        setupRow("whiteboard", {
          name: "Signal whiteboard TODO sync",
          toolName: "Projector whiteboard",
        }),
      ],
      "Projector whiteboard",
    ],
    ["an empty name gives the tool id", [setupRow("rcs", { name: "" })], "rcs"],
  ])("%s", (_name, parts, title) => {
    expect(groupTitle(parts)).toBe(title);
  });
});

describe("summarizeGroup", () => {
  it.each([
    [
      "the earliest valid next run",
      [
        toolRow("t", "a", { nextRun: at(2, 9) }),
        toolRow("t", "b", { nextRun: "garbage" }),
        toolRow("t", "c", { nextRun: at(1, 9) }),
      ],
      { nextRun: at(1, 9), isAllLogon: false, pausedCount: 0, failingCount: 0 },
    ],
    ["no next run", [toolRow("t", "a", { nextRun: null })], { nextRun: null, isAllLogon: false }],
    ["all logon", [setupRow("t", { isLogon: true, nextRun: null })], { isAllLogon: true }],
    [
      "paused and failing (ok and skipped don't count)",
      [
        toolRow("t", "a", { state: "paused" }),
        toolRow("t", "b", { lastRun: { at: at(0, 8), result: "failed", reason: "", link: null } }),
        setupRow("t", { state: "missing", lastRun: null }),
        toolRow("t", "c", { lastRun: { at: at(0, 8), result: "ok", reason: "", link: null } }),
        toolRow("t", "d", { lastRun: { at: at(0, 8), result: "skipped", reason: "", link: null } }),
      ],
      { pausedCount: 1, failingCount: 2 },
    ],
    [
      "changed outside Signal",
      [toolRow("t", "a", { changedOutside: "x" }), toolRow("t", "b")],
      { outsideCount: 1 },
    ],
  ])("%s", (_name, parts, expected) => {
    expect(summarizeGroup(parts)).toMatchObject(expected);
  });
});

describe("groupPlan", () => {
  const on = (id: string, extra: Partial<ScheduleRow> = {}) =>
    toolRow("t", id, { canPause: true, canRunNow: false, canRemove: true, ...extra });
  it.each([
    [
      "one runnable part is the Run now part",
      [on("a", { canRunNow: true }), on("b")],
      "a",
      "pause",
      2,
    ],
    [
      "two runnable parts give none",
      [on("a", { canRunNow: true }), on("b", { canRunNow: true })],
      null,
      "pause",
      2,
    ],
    [
      "mixed pauses only the running parts",
      [on("a", { state: "paused" }), on("b")],
      null,
      "pause",
      1,
    ],
    [
      "all paused resumes them",
      [on("a", { state: "paused" }), on("b", { state: "paused" })],
      null,
      "resume",
      2,
    ],
    [
      "nothing pausable or removable gives the reasons",
      [on("a", { canPause: false, canRemove: false })],
      null,
      "pause",
      0,
    ],
  ])("%s", (_name, parts, runId, verb, targets) => {
    const plan = groupPlan(groupOf(...parts));
    expect(plan.runPart?.id ?? null).toBe(runId);
    expect(plan.pauseVerb).toBe(verb);
    expect(plan.pauseTargets).toHaveLength(targets);
    if (targets > 0) return;
    expect(plan.pauseReason).toBe(NO_PAUSE_REASON);
    expect(plan.removeReason).toBe(NO_REMOVE_REASON);
  });

  it("words the Remove question for a 4-part group with 2 targets", () => {
    const wake = on("Wake", { removeImpact: "Wake stops." });
    const daemon = setupRow("t", { name: "Signal t daemon", removeImpact: "The daemon stops." });
    const group = groupOf(
      wake,
      on("b", { canRemove: false }),
      on("c", { canRemove: false }),
      daemon,
    );
    expect(groupRemoveQuestion(group, [wake, daemon])).toBe(
      'Remove 2 of the 4 parts of "Trading desk"? It removes "Wake" and "Signal t daemon". ' +
        "Wake stops. The daemon stops. 2 can't be removed and stay. " +
        "Setup tasks can be set up again from their rows.",
    );
  });
});

describe("groupOpenState", () => {
  // Regression: a save's pin forces a group open; the first click must dismiss it, not store it.
  it.each([
    [
      { isStored: false, hasPin: true, isDismissed: false },
      { isOpen: true, isDismissClick: true },
    ],
    [
      { isStored: false, hasPin: true, isDismissed: true },
      { isOpen: false, isDismissClick: false },
    ],
    [
      { isStored: true, hasPin: true, isDismissed: false },
      { isOpen: true, isDismissClick: true },
    ],
    [
      { isStored: false, hasPin: false, isDismissed: false },
      { isOpen: false, isDismissClick: false },
    ],
  ])("groupOpenState %j", (input, expected) => {
    expect(groupOpenState(input)).toEqual(expected);
  });
});
