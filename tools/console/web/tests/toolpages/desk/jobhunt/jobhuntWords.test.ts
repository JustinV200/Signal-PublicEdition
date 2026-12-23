// The job hunt page's words: kinds, skip reasons, day words, the run line and its button.
import { describe, expect, it } from "vitest";
import {
  appKind,
  appLook,
  dayWords,
  jobhuntTabWords,
  last7Words,
  runButton,
  runLine,
  skipReason,
} from "../../../../src/toolpages/desk/jobhunt/jobhuntWords";
import { parseJobhuntView } from "../../../../src/toolpages/desk/jobhunt/parse";

const NOW = new Date(2026, 11, 15, 14, 30).getTime();
const TODAY_AT = "2026-12-15 14:00";
const NEXT = new Date(2026, 11, 15, 20, 0).toISOString();
const TOMORROW = new Date(2026, 11, 16, 9, 0).toISOString();

const view = (run: string, task: unknown, applied = 2, at = TODAY_AT) => {
  const parsed = parseJobhuntView({
    run: { state: run, words: "x", fix: null, at },
    task,
    task_error: task === null ? "setup said no" : null,
    applications: { rows: [], total: 0, applied_today: applied, last7: {} },
  });
  if (!parsed) throw new Error("view didn't parse");
  return parsed;
};
const on = { state: "on", running: false, next_run: NEXT };

describe("job hunt words", () => {
  it("words kinds, skip reasons, days and the last 7 days", () => {
    expect(["skipped-captcha", "flagged-x", "needs-info", "weird"].map(appKind)).toEqual([
      "skipped",
      "flagged",
      "needs-info",
      "other",
    ]);
    expect(skipReason("skipped-captcha")).toBe("CAPTCHA");
    expect(skipReason("skipped-other")).toBeNull();
    expect(appLook("weird")).toEqual({ shape: "ring", word: "weird" });
    expect(
      ["2026-12-15", "2026-12-14", "2026-12-01"].map((d) => dayWords(d, "2026-12-15")),
    ).toEqual(["today", "Mon", "2026-12-01"]);
    expect(last7Words({ applied: 3, skipped: 2, partial: 1 })).toBe(
      "last 7 days: 3 applied · 1 partial · 2 skipped",
    );
  });

  it.each([
    [
      "going",
      on,
      TODAY_AT,
      "running",
      "triangle",
      "a run is going",
      "started 14:00 · 2 applied so far",
    ],
    [
      "finished",
      on,
      TODAY_AT,
      "2 applied today",
      "check",
      "last run finished",
      "14:00 · 2 applied · next run 20:00",
    ],
    [
      "finished",
      on,
      "2026-12-14 14:00",
      "2 applied today",
      "check",
      "last run finished",
      "Mon 14:00 · next run 20:00",
    ],
    [
      "failed",
      { ...on, next_run: TOMORROW },
      TODAY_AT,
      "2 applied today",
      "cross",
      "last run failed",
      "14:00 · 2 applied · next run Wed 09:00",
    ],
    [
      "stopped",
      { state: "off", running: false, next_run: NEXT },
      TODAY_AT,
      "2 applied today",
      "square",
      "last run stopped by you",
      "14:00 · 2 applied",
    ],
    ["none", on, TODAY_AT, "2 applied today", "ring", "no run yet", "next run 20:00"],
    ["unknown", null, TODAY_AT, "2 applied today", "half", "couldn't read the run state", "x"],
  ])("%s: tab and run line", (state, task, at, tab, shape, word, rest) => {
    const parsed = view(state, task, 2, at);
    expect(jobhuntTabWords(parsed)).toBe(tab);
    expect(runLine(parsed, NOW)).toEqual({ shape, word, rest });
  });

  it.each([
    ["going", on, { kind: "stop" }],
    ["finished", on, { kind: "run" }],
    [
      "finished",
      { state: "off", running: false },
      { kind: "run", disabledReason: "the task is off: turn it on in Settings > Tools" },
    ],
    [
      "finished",
      { state: "missing", running: false },
      { kind: "run", disabledReason: "no scheduled task: register it with Run setup again" },
    ],
    [
      "finished",
      null,
      { kind: "run", disabledReason: "couldn't read the scheduled task: setup said no" },
    ],
  ])("%s, task %j: the button", (state, task, expected) => {
    expect(runButton(view(state, task))).toEqual(expected);
  });
});
