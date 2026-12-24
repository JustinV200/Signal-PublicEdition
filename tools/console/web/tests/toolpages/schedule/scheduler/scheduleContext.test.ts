// A schedule's context names its item for the commands; an agent's wait gives none of its words.
import { describe, expect, it } from "vitest";
import { contextText } from "../../../../src/context";
import {
  scheduleContext,
  sourceErrorContext,
} from "../../../../src/toolpages/schedule/scheduler/list/scheduleContext";
import { ITEM, makeRow } from "./fixture";

const AT = { now: new Date(0), folder: null };
const FAILED = {
  at: "2026-12-24T08:00:00",
  result: "failed",
  reason: "Zanzibar",
  link: null,
} as const;

describe("a schedule's context", () => {
  it("says how the last run went and how to see more", () => {
    const text = contextText(
      scheduleContext(makeRow({ lastRun: FAILED }), "linux", "no answer"),
      AT,
    );
    expect(text).toContain("whose last run failed");
    expect(text).toContain('"Zanzibar"');
    expect(text).toContain("| no answer");
    expect(text).toContain("scheduler history --limit 20 --item s-1a2b3c4d");
  });

  it("holds none of the words of an agent's wait", () => {
    const row = makeRow({
      source: "agent",
      agent: "s-99",
      name: "Zanzibar",
      triggerWords: "when Zanzibar answers",
      lastRun: FAILED,
      item: { ...ITEM, name: "Zanzibar" },
    });
    const text = contextText(scheduleContext(row, "linux", "Zanzibar"), AT);
    expect(text).not.toContain("Zanzibar");
    expect(text).not.toContain("scheduler show");
  });

  it("points to the source that couldn't be read, not to the scheduler", () => {
    const row = { kind: "error", key: "e", sourceLabel: "Trading desk", error: "no" } as const;
    const text = contextText(sourceErrorContext({ ...row, source: "tool" }), AT);
    expect(text).toContain("setup status --json");
    expect(text).not.toContain("tools/scheduler");
  });
});
