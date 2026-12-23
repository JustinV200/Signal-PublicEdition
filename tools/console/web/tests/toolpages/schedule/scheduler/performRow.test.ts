// Each row verb reaches the right route with the right arguments (u13b plan 2.2).
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../../src/api/scheduler";
import { performRowVerb } from "../../../../src/toolpages/schedule/scheduler/list/hooks/performRow";
import type { RowVerb } from "../../../../src/toolpages/schedule/scheduler/list/hooks/performRow";
import { V2_ROWS, makeRow } from "./fixture";

vi.mock("../../../../src/api/scheduler", () => ({
  writeSchedule: vi.fn(async () => ({ ok: true })),
  cancelWait: vi.fn(async () => {}),
  runToolAction: vi.fn(async () => {}),
  setupTaskAction: vi.fn(async () => ({ ok: true, messages: [] })),
}));

describe("performRowVerb", () => {
  beforeEach(() => vi.clearAllMocks());

  it.each<[string, Parameters<typeof performRowVerb>[0], RowVerb, keyof typeof api, unknown[]]>([
    [
      "scheduler delete",
      makeRow(),
      "delete",
      "writeSchedule",
      ["delete", "s-1a2b3c4d", "Morning brief"],
    ],
    ["wait cancel", V2_ROWS.waitTime, "cancel", "cancelWait", ["w-1"]],
    [
      "tool remove",
      V2_ROWS.toolDatetime,
      "remove",
      "runToolAction",
      ["sleepmode", "wake", "remove"],
    ],
    ["tool pause", V2_ROWS.toolDay, "pause", "runToolAction", ["trading-desk", "open", "pause"]],
    ["setup remove", V2_ROWS.setupDaily, "remove", "setupTaskAction", ["jobhunt", "remove"]],
    ["setup restore", V2_ROWS.setupMissing, "restore", "setupTaskAction", ["whiteboard", "resume"]],
  ])("%s", async (_name, row, verb, fn, args) => {
    await performRowVerb(row, verb);
    expect(api[fn]).toHaveBeenCalledWith(...args);
  });

  it("refuses a verb the source doesn't take", async () => {
    await expect(performRowVerb(V2_ROWS.toolDay, "delete")).rejects.toThrow();
  });
});
