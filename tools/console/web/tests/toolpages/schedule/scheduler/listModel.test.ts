// The list's filters, counts and summary line.
import { describe, expect, it } from "vitest";
import {
  filterCounts,
  filterRows,
  summaryLine,
} from "../../../../src/toolpages/schedule/scheduler/data/listModel";
import type { ListRow } from "../../../../src/toolpages/schedule/scheduler/data/types";
import { NOW, at, makeRow } from "./fixture";

const ROWS: ListRow[] = [
  makeRow(),
  makeRow({ key: "s2", name: "Paused one", state: "paused", nextRun: null }),
  makeRow({
    key: "s3",
    name: "Unnamed",
    triggerWords: "Every 30 minutes",
    state: "watching",
    nextRun: null,
  }),
  makeRow({
    key: "t1",
    source: "tool",
    state: "scheduled",
    canPause: false,
    canRunNow: false,
    name: "Research timer",
  }),
  makeRow({ key: "t2", source: "tool", state: "scheduled", name: "Market" }),
  makeRow({ key: "u1", source: "setup", state: "on", name: "Task", nextRun: at(0, 16) }),
  {
    kind: "error",
    key: "error:mail",
    source: "tool",
    sourceLabel: "Mail",
    error: "Mail couldn't be read: down",
  },
];

describe("filters, counts and the summary line", () => {
  it.each([
    ["every row", "all", "all", 7],
    ["Setup", "setup", "all", 1],
    ["Tools (an error row counts as its source)", "tool", "all", 3],
    ["Paused", "all", "paused", 1],
    ["no match", "agent", "paused", 0],
  ] as const)("%s", (_name, source, state, count) => {
    expect(filterRows(ROWS, source, state)).toHaveLength(count);
  });

  it("counts each option and words the summary with zeros dropped and the soonest named", () => {
    const counts = filterCounts(ROWS);
    expect(counts.source).toMatchObject({ all: 7, scheduler: 3, agent: 0, tool: 3, setup: 1 });
    expect(counts.state).toMatchObject({ scheduled: 3, paused: 1, blocked: 0 });
    expect(summaryLine(ROWS, NOW)).toBe(
      "6 rows · 3 scheduled · 1 watching · 1 paused · next 16:00 Task",
    );
  });
});
