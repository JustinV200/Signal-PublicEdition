// The form's state as the person sees it (text boxes, a day list, switches), and the two ways
// into it: a blank draft for New, and `draftOf` for Edit. Pure; `toItem.ts` goes the other way.
// `draftOf` answers null for an item it can't read (an unknown trigger or action kind, a
// message_agent action), and Edit stays off for it.
import type { SchedulerItem } from "../../data/types";
import { eventDraftOf, newEventDraft, newNotifyDraft, notifyDraftOf } from "../events/model";
import type { EventDraft, NotifyDraft } from "../events/model";

export const WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export const WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

export type ScheduleKind = "once" | "every" | "daily" | "weekly" | "monthly" | "cron";
export type TriggerMode = "time" | "event";
export type ActionKind = "prompt_main" | "start_manager" | "run_skill" | "tool_command" | "notify";
export type StopKind = "never" | "on" | "after";

export interface FormDraft extends EventDraft, NotifyDraft {
  name: string;
  triggerMode: TriggerMode;
  schedule: ScheduleKind;
  at: string;
  every: string;
  everyUnit: "minutes" | "hours";
  start: string;
  time: string;
  days: string[];
  day: string;
  cron: string;
  isBetween: boolean;
  betweenFrom: string;
  betweenTo: string;
  onlyWhenAway: boolean;
  onlyWhenNotSleeping: boolean;
  cooldown: string;
  actionKind: ActionKind;
  prompt: string;
  repo: string;
  model: string;
  skill: string;
  skillArgs: string;
  command: string;
  maxPerHour: string;
  stop: StopKind;
  endDate: string;
  maxRuns: string;
  pauseSleep: boolean;
  pauseAway: boolean;
  /** A setup task's times (`HH:MM` each), for its Edit; empty in the scheduler's own form. */
  times: string[];
  /** A tool's action options as the boxes hold them (text); empty in the scheduler's own form. */
  options: Record<string, string>;
}

/** A blank form: daily at 08:00, a prompt to Main, no cooldown, no limits. */
export function newDraft(): FormDraft {
  return {
    name: "",
    triggerMode: "time",
    schedule: "daily",
    at: "",
    every: "",
    everyUnit: "minutes",
    start: "",
    time: "08:00",
    days: [],
    day: "",
    cron: "",
    isBetween: false,
    betweenFrom: "",
    betweenTo: "",
    onlyWhenAway: false,
    onlyWhenNotSleeping: false,
    cooldown: "0",
    actionKind: "prompt_main",
    prompt: "",
    repo: "",
    model: "",
    skill: "",
    skillArgs: "",
    command: "",
    maxPerHour: "",
    stop: "never",
    endDate: "",
    maxRuns: "",
    pauseSleep: false,
    pauseAway: false,
    times: [],
    options: {},
    ...newEventDraft(),
    ...newNotifyDraft(),
  };
}

const SCHEDULES: readonly string[] = ["once", "every", "daily", "weekly", "monthly", "cron"];
const ACTIONS: readonly string[] = ["prompt_main", "start_manager", "run_skill", "tool_command"];

/** A stored value as the text a box shows ("" for anything that isn't text or a number). */
const textOf = (value: unknown): string =>
  typeof value === "string" || typeof value === "number" ? String(value) : "";

function triggerFields(trigger: Record<string, unknown>): Partial<FormDraft> | null {
  const schedule = trigger.schedule;
  if (trigger.kind !== "time" || typeof schedule !== "string" || !SCHEDULES.includes(schedule))
    return null;
  const isHours = "hours" in trigger;
  return {
    triggerMode: "time",
    schedule: schedule as ScheduleKind,
    at: textOf(trigger.at),
    every: textOf(isHours ? trigger.hours : trigger.minutes),
    everyUnit: isHours ? "hours" : "minutes",
    start: textOf(trigger.start),
    time: textOf(trigger.time),
    days: Array.isArray(trigger.days) ? trigger.days.map(textOf) : [],
    day: textOf(trigger.day),
    cron: textOf(trigger.cron),
  };
}

function actionFields(action: Record<string, unknown>): Partial<FormDraft> | null {
  const notify = notifyDraftOf(action);
  if (notify) return { actionKind: "notify", ...notify };
  if (typeof action.kind !== "string" || !ACTIONS.includes(action.kind)) return null;
  return {
    actionKind: action.kind as ActionKind,
    prompt: textOf(action.prompt),
    repo: textOf(action.repo),
    model: textOf(action.model),
    skill: textOf(action.name),
    skillArgs: textOf(action.args),
    command: textOf(action.command),
  };
}

function rulesFields(item: SchedulerItem): Partial<FormDraft> {
  const { conditions, limits } = item;
  const between = (conditions.between ?? {}) as Record<string, unknown>;
  const stop: StopKind = limits.max_runs !== undefined ? "after" : limits.end_date ? "on" : "never";
  return {
    isBetween: conditions.between !== undefined,
    betweenFrom: textOf(between.from),
    betweenTo: textOf(between.to),
    onlyWhenAway: conditions.only_when_away === true,
    onlyWhenNotSleeping: conditions.only_when_not_sleeping === true,
    cooldown: String(item.cooldownMinutes),
    maxPerHour: textOf(limits.max_runs_per_hour),
    stop,
    endDate: textOf(limits.end_date),
    maxRuns: textOf(limits.max_runs),
    pauseSleep: limits.pause_during_sleep === true,
    pauseAway: limits.pause_during_away === true,
  };
}

/** `mode`'s change to the draft: a Time trigger can't carry a Notify action, so that goes back to a prompt. */
export function withTriggerMode(draft: FormDraft, mode: TriggerMode): Partial<FormDraft> {
  return mode === "time" && draft.actionKind === "notify"
    ? { triggerMode: mode, actionKind: "prompt_main" }
    : { triggerMode: mode };
}

/** The trigger part of a draft for `trigger` (time or event), or null for a kind the form can't read. */
export function triggerDraftOf(trigger: Record<string, unknown>): Partial<FormDraft> | null {
  const event = eventDraftOf(trigger);
  return event ? { triggerMode: "event" as const, ...event } : triggerFields(trigger);
}

/** The draft for `item`, or null when the form can't edit it (an unknown trigger or action kind). */
export function draftOf(item: SchedulerItem): FormDraft | null {
  const trigger = triggerDraftOf(item.trigger);
  const action = actionFields(item.action);
  if (!trigger || !action) return null;
  return { ...newDraft(), name: item.name, ...trigger, ...action, ...rulesFields(item) };
}
