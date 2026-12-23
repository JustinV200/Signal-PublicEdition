// Which form field a scheduler error belongs to. The scheduler words its refusals by dotted key
// (`trigger.cron`, `action.prompt`); a key with no field of its own goes to the status line.
// Pure.
import { EVENT_FIELD_OF } from "../events/model";
import type { FormDraft } from "./draft";

export type FieldName = keyof FormDraft;

/** The error keys the form has a field for. */
const FIELD_OF: Readonly<Record<string, FieldName>> = {
  name: "name",
  "trigger.schedule": "schedule",
  "trigger.at": "at",
  "trigger.minutes": "every",
  "trigger.hours": "every",
  "trigger.start": "start",
  "trigger.time": "time",
  "trigger.days": "days",
  "trigger.day": "day",
  "trigger.cron": "cron",
  // The between row shows one error under it, whichever of its parts the scheduler named.
  "conditions.between": "betweenFrom",
  "conditions.between.from": "betweenFrom",
  "conditions.between.to": "betweenFrom",
  "conditions.only_when_away": "onlyWhenAway",
  "conditions.only_when_not_sleeping": "onlyWhenNotSleeping",
  cooldown_minutes: "cooldown",
  "action.kind": "actionKind",
  "action.prompt": "prompt",
  "action.repo": "repo",
  "action.model": "model",
  "action.name": "skill",
  "action.args": "skillArgs",
  "action.command": "command",
  "limits.max_runs_per_hour": "maxPerHour",
  "limits.end_date": "endDate",
  "limits.max_runs": "maxRuns",
  "limits.pause_during_sleep": "pauseSleep",
  "limits.pause_during_away": "pauseAway",
  ...EVENT_FIELD_OF,
};

/** The field an error key belongs to, or null when the form has none for it. */
export function fieldOfError(key: string): FieldName | null {
  return FIELD_OF[key] ?? null;
}

export interface SplitErrors {
  /** The words to show under each field (the first when two keys land on one field). */
  byField: Partial<Record<FieldName, string>>;
  /** `<key>: <words>` for each error with no field, for the status line. */
  other: string[];
}

/** Sorts the scheduler's `errors` into the fields they belong to and the rest. */
export function splitErrors(errors: Readonly<Record<string, string>>): SplitErrors {
  const byField: SplitErrors["byField"] = {};
  const other: string[] = [];
  for (const [key, words] of Object.entries(errors)) {
    const field = fieldOfError(key);
    if (field === null) other.push(`${key}: ${words}`);
    else byField[field] ??= words;
  }
  return { byField, other };
}

/**
 * The preview's errors a person should see now: those on a field they have touched, or all of
 * them once they press Save or Test run now (so a fresh form isn't covered in refusals).
 */
export function shownPreviewErrors(
  byField: SplitErrors["byField"],
  touched: ReadonlySet<string>,
  hasPressed: boolean,
): SplitErrors["byField"] {
  if (hasPressed) return byField;
  return Object.fromEntries(Object.entries(byField).filter(([field]) => touched.has(field)));
}

/** `1 field needs fixing` / `2 fields need fixing`. */
export function countWords(count: number): string {
  return count === 1 ? "1 field needs fixing" : `${count} fields need fixing`;
}
