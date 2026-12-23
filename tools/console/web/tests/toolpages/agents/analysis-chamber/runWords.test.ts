// The chamber's run words: the phase strip's marks, the counts line, the tab words and
// which runs can be cancelled.
import { describe, expect, it } from "vitest";
import {
  canCancel,
  chamberTabWords,
  countsLine,
  createdWords,
  phaseStrip,
  publishWords,
} from "../../../../src/toolpages/agents/analysis-chamber/runWords";

const marks = (phase: string, status: string) =>
  phaseStrip({ phase, status }).map((entry) => entry.mark);

describe("phaseStrip", () => {
  it.each([
    ["running on analyse", "analyse", "running", ["check", "check", "triangle", "ring", "ring"]],
    [
      "awaiting approval on plan",
      "plan",
      "awaiting_approval",
      ["diamond", "ring", "ring", "ring", "ring"],
    ],
    ["failed on collect", "collect", "failed", ["check", "cross", "ring", "ring", "ring"]],
    [
      "cancelled on critique",
      "critique",
      "cancelled",
      ["check", "check", "check", "square", "ring"],
    ],
    ["done", "report", "done", ["check", "check", "check", "check", "check"]],
  ] as const)("%s", (_, phase, status, expected) => {
    expect(marks(phase, status)).toEqual(expected);
  });
});

describe("counts, tab words and cancel", () => {
  const runs = [
    { status: "running" },
    { status: "done" },
    { status: "done" },
    { status: "awaiting_approval" },
  ];

  it("drops zero counts, lets awaiting beat running and cancels only live runs", () => {
    expect(countsLine(runs)).toBe("1 awaiting approval · 1 running · 2 done");
    expect(chamberTabWords(runs)).toBe("1 awaiting approval");
    expect(chamberTabWords(runs.slice(0, 2))).toBe("1 running");
    expect(chamberTabWords([{ status: "done" }])).toBe("");
    expect(
      ["awaiting_approval", "queued", "running", "done", "failed", "cancelled"].map(canCancel),
    ).toEqual([true, true, true, false, false, false]);
  });
});

describe("details words", () => {
  it.each([
    [
      "personal",
      { isPersonal: true, status: "done", isPublishable: true },
      "kept personal, never published",
    ],
    [
      "publishable",
      { isPersonal: false, status: "done", isPublishable: true },
      "Main can publish it: ask Main",
    ],
    [
      "failed",
      { isPersonal: false, status: "failed", isPublishable: false },
      "nothing to publish: the run failed",
    ],
    [
      "cancelled",
      { isPersonal: false, status: "cancelled", isPublishable: false },
      "nothing to publish: the run was cancelled",
    ],
    [
      "running",
      { isPersonal: false, status: "running", isPublishable: false },
      "not yet (the report isn't done)",
    ],
  ])("publish words: %s", (_, run, words) => {
    expect(publishWords(run)).toBe(words);
  });

  it("says the day with the time for Created", () => {
    const at = new Date(2026, 11, 15, 14, 2).toISOString();
    expect(createdWords(at, new Date(2026, 11, 15, 18, 0).getTime())).toBe("today 14:02");
    const older = createdWords(at, new Date(2026, 11, 17, 18, 0).getTime());
    expect(older).not.toMatch(/today|yesterday/);
    expect(older.endsWith("14:02")).toBe(true);
  });
});
