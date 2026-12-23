// The form's pure model: a draft becomes the item the scheduler takes, an item comes back as the
// same draft, and the scheduler's error keys land on the fields (or the status line).
import { describe, expect, it } from "vitest";
import { draftOf, newDraft } from "../../../../src/toolpages/schedule/scheduler/form/model/draft";
import type { FormDraft } from "../../../../src/toolpages/schedule/scheduler/form/model/draft";
import {
  countWords,
  shownPreviewErrors,
  splitErrors,
} from "../../../../src/toolpages/schedule/scheduler/form/model/errorFields";
import { itemOf, isDirty } from "../../../../src/toolpages/schedule/scheduler/form/model/toItem";
import { ITEM } from "./fixture";

const draft = (patch: Partial<FormDraft>): FormDraft => ({ ...newDraft(), prompt: "hi", ...patch });
const PROMPT = { kind: "prompt_main", prompt: "hi" };

describe("draft to item", () => {
  it.each<[string, Partial<FormDraft>, Record<string, unknown>]>([
    [
      "once",
      { schedule: "once", at: "2026-12-20T08:00" },
      { schedule: "once", at: "2026-12-20T08:00" },
    ],
    ["every minutes", { schedule: "every", every: "30" }, { schedule: "every", minutes: 30 }],
    [
      "every hours with a start",
      { schedule: "every", every: "2", everyUnit: "hours", start: "2026-12-20T08:00" },
      { schedule: "every", hours: 2, start: "2026-12-20T08:00" },
    ],
    ["daily", {}, { schedule: "daily", time: "08:00" }],
    [
      "weekly",
      { schedule: "weekly", days: ["mon", "fri"] },
      { schedule: "weekly", days: ["mon", "fri"], time: "08:00" },
    ],
    [
      "monthly",
      { schedule: "monthly", day: "31" },
      { schedule: "monthly", day: 31, time: "08:00" },
    ],
    ["cron", { schedule: "cron", cron: "0 8 * * 1-5" }, { schedule: "cron", cron: "0 8 * * 1-5" }],
    [
      "text that isn't a number stays text",
      { schedule: "every", every: "abc" },
      { schedule: "every", minutes: "abc" },
    ],
  ])("%s", (_name, patch, trigger) => {
    expect(itemOf(draft(patch), "new").trigger).toEqual({ kind: "time", ...trigger });
  });

  it.each<[Partial<FormDraft>, Record<string, unknown>]>([
    [
      { actionKind: "start_manager", repo: "C:/r", model: "opus" },
      { kind: "start_manager", prompt: "hi", repo: "C:/r", model: "opus" },
    ],
    [
      { actionKind: "start_manager", repo: "C:/r" },
      { kind: "start_manager", prompt: "hi", repo: "C:/r" },
    ],
    [
      { actionKind: "run_skill", skill: "review", skillArgs: "main" },
      { kind: "run_skill", name: "review", args: "main" },
    ],
    [
      { actionKind: "tool_command", command: "todo-board-sync" },
      { kind: "tool_command", command: "todo-board-sync" },
    ],
  ])("action %j", (patch, action) => {
    expect(itemOf(draft(patch), "new").action).toEqual(action);
  });

  it("leaves out what is empty on new, and sends null for it on edit", () => {
    expect(itemOf(draft({}), "new")).toEqual({
      trigger: { kind: "time", schedule: "daily", time: "08:00" },
      cooldown_minutes: 0,
      action: PROMPT,
    });
    expect(itemOf(draft({}), "edit")).toMatchObject({ name: null, conditions: null, limits: null });
    const full = itemOf(
      draft({
        name: " Brief ",
        isBetween: true,
        betweenFrom: "22:00",
        betweenTo: "07:00",
        stop: "after",
        maxRuns: "5",
        maxPerHour: "2",
        pauseAway: true,
      }),
      "edit",
    );
    expect(full).toMatchObject({
      name: "Brief",
      conditions: { between: { from: "22:00", to: "07:00" } },
      limits: { max_runs_per_hour: 2, max_runs: 5, pause_during_away: true },
    });
  });
});

describe("an item as a draft", () => {
  it("round-trips an editable item, and refuses what it can't read", () => {
    const item = {
      ...ITEM,
      trigger: { kind: "time", schedule: "weekly", days: ["mon", "tue"], time: "07:30" },
      action: { kind: "run_skill", name: "review", args: "x" },
      conditions: { only_when_away: true },
      limits: { end_date: "2027-01-31" },
      cooldownMinutes: 15,
    };
    const initial = draftOf(item);
    expect(initial).not.toBeNull();
    expect(itemOf(initial as FormDraft, "edit")).toEqual({
      name: "Morning brief",
      trigger: item.trigger,
      conditions: item.conditions,
      limits: item.limits,
      cooldown_minutes: 15,
      action: item.action,
    });
    expect(isDirty({ ...(initial as FormDraft), cooldown: "20" }, initial as FormDraft)).toBe(true);
    expect(draftOf({ ...ITEM, trigger: { kind: "not_a_kind" } })).toBeNull();
    expect(
      draftOf({
        ...ITEM,
        trigger: { kind: "time", schedule: "daily", time: "08:00" },
        action: { kind: "message_agent" },
      }),
    ).toBeNull();
  });
});

describe("the scheduler's errors", () => {
  it("map to fields, the rest to the status line", () => {
    const { byField, other } = splitErrors({
      "trigger.cron": "bad cron",
      "trigger.minutes": "too short",
      "conditions.between.to": "bad time",
      "action.prompt": "Fill this in.",
      "trigger.kind": "unknown kind",
    });
    expect(byField).toEqual({
      cron: "bad cron",
      every: "too short",
      betweenFrom: "bad time",
      prompt: "Fill this in.",
    });
    expect(other).toEqual(["trigger.kind: unknown kind"]);
    expect([countWords(1), countWords(2)]).toEqual([
      "1 field needs fixing",
      "2 fields need fixing",
    ]);
  });
});

describe("shownPreviewErrors", () => {
  // A fresh form isn't covered in refusals: only touched fields show, until Save is pressed.
  it.each([
    ["nothing touched", [], false, {}],
    ["one touched", ["cron"], false, { cron: "bad cron" }],
    ["pressed", [], true, { cron: "bad cron", time: "bad time" }],
  ])("%s", (_name, touched, hasPressed, expected) => {
    const byField = { cron: "bad cron", time: "bad time" };
    expect(shownPreviewErrors(byField, new Set(touched), hasPressed)).toEqual(expected);
  });
});
