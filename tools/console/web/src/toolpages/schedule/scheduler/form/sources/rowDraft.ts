// A row's form draft (u13b plan 5.9): the boxes' starting values for Edit of any source. A
// scheduler item reads through `draftOf`; a wait from its trigger and its words; a tool from its
// `when` (a time of day, or a date and time) and options; a setup task from its times, or its
// repeat. Null means the form can't edit this row. Pure.
import type { ScheduleRow } from "../../data/types";
import { draftOf, newDraft, triggerDraftOf } from "../model/draft";
import type { FormDraft } from "../model/draft";

const MINUTES_PER_HOUR = 60;
const WAITING_FOR = /^Waiting for: /;

/** The options' values as the boxes hold them (text). */
const optionTexts = (row: ScheduleRow): Record<string, string> =>
  Object.fromEntries(row.options.map((option) => [option.name, String(option.value)]));

function waitDraft(row: ScheduleRow): FormDraft | null {
  const trigger = row.item ? triggerDraftOf(row.item.trigger) : null;
  if (!row.item || !trigger) return null;
  // What it waits for: the item's words, else the row's own (`Waiting for: <what>`).
  const text = row.item.action.text;
  const what = typeof text === "string" ? text : row.name.replace(WAITING_FOR, "");
  return { ...newDraft(), ...trigger, name: what };
}

function toolDraft(row: ScheduleRow): FormDraft | null {
  const { when } = row;
  const options = optionTexts(row);
  if (when?.kind === "time_of_day")
    return { ...newDraft(), name: row.name, schedule: "daily", time: when.value, options };
  if (when?.kind === "datetime")
    return { ...newDraft(), name: row.name, schedule: "once", at: when.value, options };
  // A tool with options but no time of its own: only the options change.
  return when === null && row.options.length > 0
    ? { ...newDraft(), name: row.name, options }
    : null;
}

function setupDraft(row: ScheduleRow): FormDraft | null {
  const { when } = row;
  if (when?.kind === "daily")
    return {
      ...newDraft(),
      name: row.name,
      schedule: "daily",
      times: when.times,
      time: when.times[0] ?? "",
    };
  if (when?.kind !== "interval") return null;
  const isHours = when.minutes % MINUTES_PER_HOUR === 0;
  return {
    ...newDraft(),
    name: row.name,
    schedule: "every",
    every: String(isHours ? when.minutes / MINUTES_PER_HOUR : when.minutes),
    everyUnit: isHours ? "hours" : "minutes",
  };
}

/** The draft for Edit of `row`, or null when the form can't edit it. */
export function draftForRow(row: ScheduleRow): FormDraft | null {
  if (row.source === "agent") return waitDraft(row);
  if (row.source === "tool") return toolDraft(row);
  if (row.source === "setup") return setupDraft(row);
  return row.item ? draftOf(row.item) : null;
}
