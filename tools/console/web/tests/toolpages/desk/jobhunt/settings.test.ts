// The job hunt run settings' pure modules: the GET parser, the draft helpers and the words.
import { describe, expect, it } from "vitest";
import {
  addTime,
  chipProblem,
  problemOf,
  removeTime,
  toBody,
  toggleDay,
} from "../../../../src/toolpages/desk/jobhunt/settings/draft";
import type { Draft } from "../../../../src/toolpages/desk/jobhunt/settings/draft";
import { parseRunSettings } from "../../../../src/toolpages/desk/jobhunt/settings/parseRunSettings";
import { clampStep } from "../../../../src/ui";
import {
  missingWords,
  nextRunLine,
  summaryLine,
} from "../../../../src/toolpages/desk/jobhunt/settings/settingsWords";

const WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const payload = (over: Record<string, unknown> = {}) => ({
  available: true,
  settings: {
    schedule: {
      mode: "times",
      times: ["09:00", "14:00"],
      days: WEEK,
      every_hours: 3,
      start: "09:00",
      end: "21:00",
    },
    pause: { paused: false, until: null },
    run: { per_run: 5, search_rounds: 2, model: "opus", locations: ["Exampleton"], roles: ["QA"] },
  },
  limits: {
    per_run: [1, 10],
    search_rounds: [1, 5],
    max_times: 6,
    every_hours: [2, 3],
    max_chips: 10,
    chip_chars: 60,
    note_chars: 500,
    max_notes: 30,
    days: WEEK,
  },
  models: [{ value: "sonnet", label: "sonnet (recommended)", reason: "cheap" }],
  words: { schedule: "Every day at 9:00 AM and 2:00 PM", pause: null, warnings: [] },
  next_run: "2026-12-15T14:00:00-05:00",
  task: "on",
  notes: [{ id: "n-1a2b3c4d", at: "2026-12-15T14:03:05", text: "hi", file: null }],
  notes_unreadable: 0,
  config_error: null,
  ...over,
});
const view = (over: Record<string, unknown> = {}) => {
  const read = parseRunSettings(payload(over));
  if (!read?.available) throw new Error("didn't parse");
  return read.view;
};

describe("parseRunSettings", () => {
  it.each([
    ["the full payload", payload(), "typed"],
    ["no schedule block", payload({ settings: { pause: {}, run: {} } }), null],
    ["a wrong-typed task", payload({ task: 7 }), null],
    ["not an object", "nope", null],
    ["unavailable", { available: false, words: "no CLI" }, "unavailable"],
  ])("reads %s", (_name, data, want) => {
    const read = parseRunSettings(data);
    if (want === null) return expect(read).toBeNull();
    expect(read?.available).toBe(want === "typed");
    if (read?.available) {
      expect(read.view.settings.run.perRun).toBe(5);
      expect(read.view.notes[0]?.id).toBe("n-1a2b3c4d");
    }
  });
});

const draft = (): Draft => view().settings;

it("edits and saves the work and scan blocks only when the job runner sends them", () => {
  const base = payload().settings;
  const run = { ...base.run, field: "nursing", level: "", sources: ["web-search"] };
  const scan = { title_words: [], exclude_words: ["agency"], searches: [] };
  const newer = view({ settings: { ...base, run, scan }, missing: ["experience level"] });
  const edited = { ...newer.settings, work: { field: "law", level: "mid", sources: [] } };
  expect(toBody(edited, newer.settings)).toMatchObject({
    run: { field: "law", level: "mid", sources: [] },
    scan,
  });
  expect(newer.missing).toEqual(["experience level"]);
  expect([view().settings.work, view().settings.scan, view().missing]).toEqual([null, null, []]);
});

describe("draft helpers", () => {
  it("refuses a duplicate time, too many times and the last time", () => {
    const base = draft();
    expect(addTime(base, "09:00", 6)).toBe(base);
    expect(addTime(base, "10:00", 2)).toBe(base);
    expect(addTime(base, "10:00", 6).schedule.times).toEqual(["09:00", "14:00", "10:00"]);
    const one = { ...base, schedule: { ...base.schedule, times: ["09:00"] } };
    expect(removeTime(one, 0)).toBe(one);
    expect(removeTime(base, 0).schedule.times).toEqual(["14:00"]);
  });

  it("refuses to turn the last day off and keeps the week's order", () => {
    const base = draft();
    const one = { ...base, schedule: { ...base.schedule, days: ["wed"] } };
    expect(toggleDay(one, "wed", WEEK)).toBe(one);
    expect(toggleDay(one, "mon", WEEK).schedule.days).toEqual(["mon", "wed"]);
  });

  it("holds steppers inside their bounds", () => {
    expect([
      clampStep(10, 1, [1, 10]),
      clampStep(1, -1, [1, 10]),
      clampStep(5, 1, [1, 10]),
    ]).toEqual([10, 1, 6]);
  });

  it("words what is wrong with a draft and a chip", () => {
    const base = draft();
    const twice = { ...base, schedule: { ...base.schedule, times: ["09:00", "09:00"] } };
    expect(problemOf(twice)).toMatch(/twice/);
    const backwards = {
      ...base,
      schedule: { ...base.schedule, mode: "every" as const, start: "21:00", end: "09:00" },
    };
    expect(problemOf(backwards)).toMatch(/before/);
    const { limits } = view();
    expect(chipProblem("a;b", [], limits)).toMatch(/semicolon/);
    expect(chipProblem("exampleton", ["Exampleton"], limits)).toMatch(/already/);
    expect(chipProblem("x".repeat(61), [], limits)).toMatch(/60/);
    expect(chipProblem("Sampleville", ["Exampleton"], limits)).toBeNull();
  });

  it("sends nothing for an unchanged draft and the three blocks for a changed one", () => {
    const base = draft();
    expect(toBody(base, base)).toBeNull();
    const reordered = { ...base, schedule: { ...base.schedule, times: ["14:00", "09:00"] } };
    expect(toBody(reordered, base)).toBeNull();
    expect(toBody(base, base, true)?.run.per_run).toBe(5); // forced: a broken file is rewritten
    const edited = { ...base, run: { ...base.run, perRun: 7 } };
    const body = toBody(edited, base);
    expect(Object.keys(body ?? {})).toEqual(["schedule", "pause", "run"]);
    expect(body?.run.per_run).toBe(7);
    expect(body?.pause).toEqual({ paused: false, until: null });
  });
});

describe("settings words", () => {
  const NOW = new Date(2026, 11, 15, 12, 0).getTime();
  const next = new Date(2026, 11, 15, 14, 0).toISOString();

  it("says where each missing value is filled in", () => {
    expect(missingWords(["base resume", "places"])).toBe(
      "base resume (in Settings); places (in Run settings below)",
    );
    expect(missingWords(["roles"])).toBe("roles (in Run settings below)");
  });

  it("words the summary line with and without a pause", () => {
    expect(summaryLine(view({ next_run: next }), NOW)).toMatch(
      /^5 jobs a run · Every day at 9:00 AM and 2:00 PM · next run .+ · opus$/,
    );
    const paused = view({
      next_run: null,
      words: { schedule: "Every day", pause: "Paused until Sat Dec 20", warnings: [] },
    });
    expect(summaryLine(paused, NOW)).toBe(
      "5 jobs a run · Every day · no run planned: paused · opus · Paused until Sat Dec 20",
    );
    // The panel hides its warnings while it is closed.
    const warned = view({ words: { schedule: "Every day", pause: null, warnings: ["Differs."] } });
    expect(summaryLine(warned, NOW)).toMatch(/^1 warning inside · 5 jobs a run · /);
  });

  it.each([
    ["missing", "no scheduled task: register it with Run setup again"],
    ["off", "the task is off: turn it on in Settings > Tools"],
    ["unknown", "the scheduled task couldn't be read"],
  ])("says why no run is planned when the task is %s", (task, why) => {
    expect(nextRunLine(view({ next_run: null, task }), NOW)).toBe(`no run planned: ${why}`);
  });
});
