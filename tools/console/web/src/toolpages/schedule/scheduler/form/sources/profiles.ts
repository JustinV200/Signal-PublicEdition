// What the one form may change for each kind of row (u13b plan 3): a profile per source. A locked
// section is drawn disabled with its words (`locks`), the schedule and trigger choices are
// narrowed, and the live preview and Test run now are swapped for a line of words where the
// source's own tool works the next run out. The scheduler's own rows, and New, have no locks.
// Pure: every string is words for a person, never a reason to look at colour.
import type { ScheduleRow, SourceKind, ToolOption } from "../../data/types";
import type { ScheduleKind } from "../model/draft";

export type SectionId = "name" | "trigger" | "onlyWhen" | "cooldown" | "action" | "limits";

export interface FormProfile {
  source: SourceKind;
  /** Section to the words for why it can't change. */
  locks: Partial<Record<SectionId, string>>;
  /** The schedule kinds the select offers; null for all. */
  schedules: readonly ScheduleKind[] | null;
  /** Said under the schedule select when it offers one kind. */
  scheduleReason?: string;
  /** Whether the Event choice is on. */
  allowsEvent: boolean;
  /** Setup `daily`: the Time box is a list of times. */
  isMultiTime: boolean;
  /** Whether `Repeat every` has its `Starting` box. */
  hasStart: boolean;
  /** The Time box's hint (`New York time, trading days only`). */
  timeHint?: string;
  nameLabel: string;
  nameHint: string;
  /** Set: no live preview; these words stand in its place. */
  previewReason?: string;
  /** Set: no Test run now; these words stand in its place. */
  testReason?: string;
  options: ToolOption[];
}

/** The scheduler's own form: New and Edit of a scheduler item. */
export const SCHEDULER_PROFILE: FormProfile = {
  source: "scheduler",
  locks: {},
  schedules: null,
  allowsEvent: true,
  isMultiTime: false,
  hasStart: true,
  nameLabel: "Name",
  nameHint: "What the list calls it. Empty: the trigger's words are used.",
  options: [],
};

/** Who is asking: the agent's name for a wait's Action words, and whose task manager to name. */
export interface ProfileContext {
  agentName: string;
  platform: "windows" | "linux";
}

/** A wait: its words and its trigger can change; it only ever messages its agent, once. */
function waitProfile(row: ScheduleRow, ctx: ProfileContext): FormProfile {
  const fixed = "A wait fires once and only messages its agent.";
  // An event wait: its words change but not its trigger (the row's own words say why).
  const triggerLock = row.canEdit ? (row.whyNot.edit ?? undefined) : undefined;
  return {
    ...SCHEDULER_PROFILE,
    source: "agent",
    locks: {
      ...(triggerLock ? { trigger: triggerLock } : {}),
      onlyWhen: fixed,
      cooldown: fixed,
      action: `A wait always messages ${ctx.agentName}.`,
      limits: fixed,
    },
    nameLabel: "What it waits for",
    nameHint: "What the agent is told when this fires.",
    previewReason: triggerLock,
    testReason: "A test would message the agent now, so waits have none.",
  };
}

/** A tool's own schedule: its time (and its options) change; the scheduler's rules don't apply. */
function toolProfile(row: ScheduleRow): FormProfile {
  const tool = row.sourceLabel;
  const own = `${tool} runs this itself; the scheduler's rules don't apply.`;
  const { when } = row;
  const isDay = when?.kind === "time_of_day";
  const tz = when && "tz" in when ? when.tz : null;
  const timeHint =
    tz === "America/New_York" ? "New York time, trading days only" : tz ? `${tz} time` : undefined;
  const noTime = when === null ? `${tool}'s time can't be changed here.` : undefined;
  return {
    ...SCHEDULER_PROFILE,
    source: "tool",
    locks: {
      name: `${tool} names its own schedules.`,
      ...(noTime ? { trigger: noTime } : {}),
      onlyWhen: own,
      cooldown: own,
      ...(row.options.length > 0 ? {} : { action: `${tool} runs its own action.` }),
      limits: own,
    },
    schedules: [isDay ? "daily" : "once"],
    scheduleReason: isDay
      ? `${tool} runs this once a day; only the time changes.`
      : `${tool} runs this once; only when changes.`,
    allowsEvent: false,
    timeHint,
    previewReason: `${tool} works out the next run after Save.`,
    testReason: `${tool} runs its own action, so there's no test run.`,
    options: row.options,
  };
}

/** One of setup's tasks: only its time changes (a list of times, or how often). */
function setupProfile(row: ScheduleRow, ctx: ProfileContext): FormProfile {
  const isLinux = ctx.platform === "linux";
  const place = isLinux ? "systemd" : "Task Scheduler";
  const own = `${place} runs this ${isLinux ? "timer" : "task"}; the scheduler's rules don't apply.`;
  const isDaily = row.when?.kind === "daily";
  return {
    ...SCHEDULER_PROFILE,
    source: "setup",
    locks: {
      name: "Setup names its tasks.",
      onlyWhen: own,
      cooldown: own,
      action: `It runs ${row.tool ?? "its tool"}'s own job.`,
      limits: own,
    },
    schedules: [isDaily ? "daily" : "every"],
    scheduleReason: isDaily
      ? "Setup runs this once a day; only the times change."
      : "Setup repeats this task; only how often changes.",
    allowsEvent: false,
    isMultiTime: isDaily,
    hasStart: false,
    previewReason: `${place} works out the next run after Save.`,
    testReason: "Setup runs this task itself, so there's no test run.",
  };
}

/** The profile for `row` (undefined: New), or the scheduler's own for a scheduler item. */
export function profileFor(row: ScheduleRow | undefined, ctx: ProfileContext): FormProfile {
  if (!row) return SCHEDULER_PROFILE;
  if (row.source === "agent") return waitProfile(row, ctx);
  if (row.source === "tool") return toolProfile(row);
  if (row.source === "setup") return setupProfile(row, ctx);
  return SCHEDULER_PROFILE;
}
