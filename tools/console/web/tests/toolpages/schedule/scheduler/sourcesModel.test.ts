// What the form may change per source: the profile, the draft a row opens with, and what Save
// sends (only what changed), with the API faked (u13b plan 5.9).
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../../src/api/scheduler";
import {
  draftForRow,
  profileFor,
  saveForRow,
} from "../../../../src/toolpages/schedule/scheduler/form/sources";
import type { FormDraft } from "../../../../src/toolpages/schedule/scheduler/form/model/draft";
import { V2_ROWS, makeRow } from "./fixture";

vi.mock("../../../../src/api/scheduler", () => ({
  setToolSchedule: vi.fn(async () => {}),
  setSetupWhen: vi.fn(async () => ({ ok: true, messages: [] })),
  editWait: vi.fn(async () => {}),
}));

const CTX = { agentName: "Jobs", platform: "windows" } as const;
const EVENT_WORDS = "you can change its words, but not its trigger: it waits for an event";

describe("profileFor and draftForRow", () => {
  it.each([
    ["scheduler item", makeRow(), {}, {}],
    ["time wait", V2_ROWS.waitTime, { name: "check the board", time: "09:00" }, { trigger: false }],
    [
      "event wait",
      V2_ROWS.waitEvent,
      { name: "the offer mail", triggerMode: "event" },
      { trigger: true, preview: true },
    ],
    [
      "tool time",
      V2_ROWS.toolDay,
      { schedule: "daily", time: "09:30" },
      { name: true, schedules: ["daily"] },
    ],
    [
      "tool datetime",
      V2_ROWS.toolDatetime,
      { schedule: "once", at: "2026-12-16T07:00" },
      { name: true, schedules: ["once"] },
    ],
    [
      "setup daily",
      V2_ROWS.setupDaily,
      { times: ["07:00", "12:00", "19:00"] },
      { name: true, schedules: ["daily"], multi: true },
    ],
    [
      "setup interval",
      V2_ROWS.setupInterval,
      { schedule: "every", every: "2", everyUnit: "hours" },
      { name: true, schedules: ["every"] },
    ],
  ] as const)("%s", (_name, row, draftPart, expected) => {
    const profile = profileFor(row, CTX);
    expect(draftForRow(row)).toMatchObject(draftPart);
    const locks = profile.locks as Record<string, string | undefined>;
    expect(locks.name !== undefined).toBe("name" in expected);
    if ("trigger" in expected)
      expect(locks.trigger).toBe(expected.trigger ? EVENT_WORDS : undefined);
    if ("preview" in expected) expect(profile.previewReason).toBe(EVENT_WORDS);
    if ("schedules" in expected) expect(profile.schedules).toEqual(expected.schedules);
    expect(profile.isMultiTime).toBe("multi" in expected);
  });
});

describe("saveForRow", () => {
  beforeEach(() => vi.clearAllMocks());
  const run = (row: Parameters<typeof saveForRow>[0], patch: Partial<FormDraft>) => {
    const initial = draftForRow(row) as FormDraft;
    return saveForRow(row, { ...initial, ...patch }, initial);
  };

  it.each([
    [
      "tool time",
      V2_ROWS.toolDay,
      { time: "10:00" },
      "setToolSchedule",
      ["trading-desk", "open", { when: "10:00" }],
    ],
    [
      "tool datetime",
      V2_ROWS.toolDatetime,
      { at: "2026-12-17T06:30" },
      "setToolSchedule",
      ["sleepmode", "wake", { when: "2026-12-17T06:30" }],
    ],
    [
      "setup daily",
      V2_ROWS.setupDaily,
      { times: ["08:00", "20:00"] },
      "setSetupWhen",
      ["jobhunt", "08:00,20:00"],
    ],
    [
      "setup changed outside Signal, unchanged draft",
      { ...V2_ROWS.setupDaily, changedOutside: "Task Scheduler runs it at 07:30" },
      {},
      "setSetupWhen",
      ["jobhunt", "07:00,12:00,19:00"],
    ],
    [
      "setup interval, hours",
      V2_ROWS.setupInterval,
      { every: "3" },
      "setSetupWhen",
      ["calendar", "180min"],
    ],
    [
      "wait, words only",
      V2_ROWS.waitEvent,
      { name: "new words" },
      "editWait",
      ["w-2", { what: "new words" }],
    ],
    [
      "wait, time only",
      V2_ROWS.waitTime,
      { time: "10:00" },
      "editWait",
      ["w-1", { trigger: { kind: "time", schedule: "daily", time: "10:00" } }],
    ],
  ] as const)("%s sends only what changed", async (_name, row, patch, fn, args) => {
    const result = await run(row, patch as Partial<FormDraft>);
    expect(result.isSaved).toBe(true);
    expect(api[fn]).toHaveBeenCalledWith(...args);
  });

  it("words a refusal under the time field", async () => {
    vi.mocked(api.setToolSchedule).mockRejectedValueOnce(new Error("the desk is halted"));
    expect(await run(V2_ROWS.toolDay, { time: "10:00" })).toEqual({
      isSaved: false,
      words: "✗ Not saved: the desk is halted",
      byField: { time: "the desk is halted" },
    });
  });
});
