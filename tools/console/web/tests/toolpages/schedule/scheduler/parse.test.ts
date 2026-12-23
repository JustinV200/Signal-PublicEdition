// The Scheduler provider's data at the page's boundary, and the tab words from it.
import { describe, expect, it } from "vitest";
import { parseSchedulerView } from "../../../../src/toolpages/schedule/scheduler/data/parse";
import { schedulerTabWords } from "../../../../src/toolpages/schedule/scheduler/data/tabWords";

const row = (extra: Record<string, unknown>) => ({
  kind: "row",
  key: "scheduler:s-1a2b3c4d",
  source: "scheduler",
  source_label: "Scheduler",
  id: "s-1a2b3c4d",
  name: "Morning brief",
  trigger_words: "Every day at 8:00 AM",
  state: "scheduled",
  ...extra,
});
const CHECK = { ok: true, words: "daemon running", fix: null, command: null };
const view = (...rows: unknown[]) => ({ rows, check: CHECK });

describe("parseSchedulerView", () => {
  it("parses rows, error rows and the facts, dropping what it can't read", () => {
    const parsed = parseSchedulerView({
      ...view(
        row({ next_run: "2026-12-16T08:00:00-05:00", last_run: { at: "x", result: "odd" } }),
        { kind: "error", key: "error:mail", source: "tool", source_label: "Mail", error: "down" },
        row({ key: "" }),
        row({ kind: "banner" }),
        row({ key: "setup:rcs", state: "not_running", source: "setup" }),
      ),
      approval: { state: "not_approved", approved_at: null },
      caps: { global_runs_per_hour: 12 },
    });

    expect(parsed.rows.map((r) => r.key)).toEqual([
      "scheduler:s-1a2b3c4d",
      "error:mail",
      "setup:rcs",
    ]);
    const first = parsed.rows[0];
    expect(first.kind === "row" && first.nextRun).toBe("2026-12-16T08:00:00-05:00");
    expect(first.kind === "row" && first.lastRun).toEqual({
      at: "x",
      result: null,
      reason: "",
      link: null,
    });
    expect(parsed.rows[2].kind === "row" && parsed.rows[2].state).toBe("notRunning");
    expect(parsed.approval.state).toBe("notApproved");
    expect(parsed.caps).toMatchObject({ globalRunsPerHour: 12, minIntervalMinutes: 5 });
  });

  it("reads a missing health check as not ok, and bad data as nothing", () => {
    expect(parseSchedulerView({ rows: [] }).check.ok).toBe(false);
    expect(parseSchedulerView(null)).toMatchObject({ rows: [], failedSources: [] });
    for (const state of ["weird", "constructor"]) {
      expect(parseSchedulerView({ rows: [row({ state })] }).rows[0]).toMatchObject({
        state: "ended",
      });
    }
    expect(parseSchedulerView({ approval: { state: "toString" } }).approval.state).toBe("unknown");
  });
});

describe("a row's v2 keys", () => {
  // A v1-shaped or hostile row reads as a row that can do nothing more.
  it.each([
    ["v1 row", {}, { canRemove: false, canEdit: false, when: null, options: [] }],
    ["can_remove not true", { can_remove: "yes" }, { canRemove: false }],
    ["unknown when kind", { when: { kind: "weekly", value: "x" } }, { when: null }],
    [
      "seven daily times, one bad",
      {
        when: {
          kind: "daily",
          times: ["07:00", "x", "08:00", "09:00", "10:00", "11:00", "12:00", "13:00"],
        },
      },
      { when: { kind: "daily", times: ["07:00", "08:00", "09:00", "10:00", "11:00", "12:00"] } },
    ],
    [
      "options: one with no name, one reserved name, one with a wrong value",
      {
        options: [
          { type: "bool", value: true },
          { name: "when", type: "bool", value: true },
          { name: "n", type: "int", value: "5" },
          { name: "loud", label: "Loud", type: "bool", value: true },
        ],
      },
      { options: [{ name: "loud", label: "Loud", type: "bool", value: true }] },
    ],
  ])("%s", (_name, extra, expected) => {
    expect(parseSchedulerView(view(row(extra))).rows[0]).toMatchObject(expected);
  });
});

describe("schedulerTabWords", () => {
  const NOW = new Date(2026, 11, 15, 12, 0).getTime(); // Tuesday 15 Dec, 12:00 local
  const at = (day: number, hour: number) => new Date(2026, 11, day, hour, 0).toISOString();

  it.each([
    [
      "a blocked row beats a next run",
      view(row({ state: "blocked", next_run: at(15, 14) })),
      "1 blocked",
    ],
    ["a run later today", view(row({ next_run: at(15, 14) })), "next 14:00"],
    ["a run on Thursday", view(row({ next_run: at(17, 8) })), "next Thu 08:00"],
    ["a run past a week away", view(row({ next_run: at(30, 8) })), "next 30 Dec 08:00"],
    ["no next run", view(row({ state: "paused" })), ""],
    ["malformed data", "nope", ""],
  ])("%s", (_, data, expected) => {
    expect(schedulerTabWords(data, NOW)).toBe(expected);
  });
});
