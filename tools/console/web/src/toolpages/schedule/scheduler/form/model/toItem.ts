// A draft as the scheduler's item JSON (the shapes in `sched/triggers/time/schema.py` and
// `actions/schemas.py`). The form checks nothing itself: a box the scheduler would call a
// number but that isn't one stays text, so the scheduler words the refusal. Pure.
import { eventTriggerOf, notifyActionOf } from "../events/model";
import type { FormDraft } from "./draft";
import { numberOrText, present } from "./values";

/** Whether the form is making a new item or changing a saved one (an edit sends `null` to remove). */
export type FormMode = "new" | "edit";

/** The time trigger JSON: only the chosen schedule's fields, `start` only when filled. */
function timeTriggerOf(draft: FormDraft): Record<string, unknown> {
  const base = { kind: "time", schedule: draft.schedule };
  switch (draft.schedule) {
    case "once":
      return { ...base, at: draft.at };
    case "every":
      return {
        ...base,
        ...present(draft.everyUnit, numberOrText(draft.every)),
        ...present("start", draft.start),
      };
    case "daily":
      return { ...base, time: draft.time };
    case "weekly":
      return { ...base, days: draft.days, time: draft.time };
    case "monthly":
      return { ...base, ...present("day", numberOrText(draft.day)), time: draft.time };
    case "cron":
      return { ...base, cron: draft.cron };
  }
}

/** The trigger JSON for the chosen mode (time or event). */
export function triggerOf(draft: FormDraft): Record<string, unknown> {
  return draft.triggerMode === "event" ? eventTriggerOf(draft) : timeTriggerOf(draft);
}

function conditionsOf(draft: FormDraft): Record<string, unknown> {
  return {
    ...(draft.isBetween ? { between: { from: draft.betweenFrom, to: draft.betweenTo } } : {}),
    ...(draft.onlyWhenAway ? { only_when_away: true } : {}),
    ...(draft.onlyWhenNotSleeping ? { only_when_not_sleeping: true } : {}),
  };
}

/** The action JSON for the chosen kind. */
export function actionOf(draft: FormDraft): Record<string, unknown> {
  switch (draft.actionKind) {
    case "prompt_main":
      return { kind: "prompt_main", prompt: draft.prompt };
    case "start_manager":
      return {
        kind: "start_manager",
        prompt: draft.prompt,
        repo: draft.repo,
        ...present("model", draft.model),
      };
    case "run_skill":
      return { kind: "run_skill", name: draft.skill, ...present("args", draft.skillArgs) };
    case "tool_command":
      return { kind: "tool_command", command: draft.command };
    case "notify":
      return notifyActionOf(draft);
  }
}

function limitsOf(draft: FormDraft): Record<string, unknown> {
  return {
    ...present("max_runs_per_hour", numberOrText(draft.maxPerHour)),
    // Stop on/after with the box empty sends the empty value, so the scheduler words the error
    // instead of the item quietly saving as "never".
    ...(draft.stop === "on" ? { end_date: draft.endDate } : {}),
    ...(draft.stop === "after" ? { max_runs: numberOrText(draft.maxRuns) ?? "" } : {}),
    ...(draft.pauseSleep ? { pause_during_sleep: true } : {}),
    ...(draft.pauseAway ? { pause_during_away: true } : {}),
  };
}

/**
 * The item to send. New: an empty name, conditions or limits is left out. Edit: it is `null`,
 * which removes the field from the saved item. The owner is never here (the server sets it).
 */
export function itemOf(draft: FormDraft, mode: FormMode): Record<string, unknown> {
  const empty = mode === "edit" ? null : undefined;
  const conditions = conditionsOf(draft);
  const limits = limitsOf(draft);
  const name = draft.name.trim();
  const optional = {
    name: name === "" ? empty : name,
    conditions: Object.keys(conditions).length ? conditions : empty,
    limits: Object.keys(limits).length ? limits : empty,
  };
  return {
    ...Object.fromEntries(Object.entries(optional).filter(([, value]) => value !== undefined)),
    trigger: triggerOf(draft),
    ...present("cooldown_minutes", numberOrText(draft.cooldown)),
    action: actionOf(draft),
  };
}

/** Whether `draft` differs from `initial` in anything the item would carry (a row's times and options too). */
export function isDirty(draft: FormDraft, initial: FormDraft): boolean {
  const view = (value: FormDraft) =>
    JSON.stringify([itemOf(value, "edit"), value.times, value.options]);
  return view(draft) !== view(initial);
}
