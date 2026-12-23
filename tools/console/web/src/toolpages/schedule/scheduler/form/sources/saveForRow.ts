// Saves an Edit of a wait, a tool's schedule or a setup task (u13b plan 5.9): one call per source
// with only what changed. The scheduler's own rows and New go through `saveSchedule` instead
// (`hooks/useSave.ts`). A refusal is words, not field keys: they go to the status line and under
// the time field.
import { editWait, setSetupWhen, setToolSchedule } from "../../../../../api/scheduler";
import { displayName } from "../../data/rowWords";
import type { ScheduleRow, ToolOption } from "../../data/types";
import type { FieldErrors } from "../Field";
import type { FormDraft } from "../model/draft";
import { triggerOf } from "../model/toItem";

export interface SaveResult {
  isSaved: boolean;
  /** The status line. */
  words: string;
  /** Where the refusal's words go (the row's time field). */
  byField: FieldErrors;
}

const MINUTES_PER_HOUR = 60;
type OptionValue = string | number | boolean;

/** A tool option's text back to its type (`true`, `5`, or the text itself). */
function optionValue(option: ToolOption, text: string): OptionValue {
  if (option.type === "bool") return text === "true";
  return option.type === "int" ? Number(text) : text;
}

/** The options whose box changed, typed. */
function changedOptions(row: ScheduleRow, draft: FormDraft, initial: FormDraft) {
  const changed: Record<string, OptionValue> = {};
  for (const option of row.options) {
    if (draft.options[option.name] !== initial.options[option.name])
      changed[option.name] = optionValue(option, draft.options[option.name] ?? "");
  }
  return changed;
}

async function saveWait(row: ScheduleRow, draft: FormDraft, initial: FormDraft): Promise<void> {
  const trigger = triggerOf(draft);
  const isTriggerChanged = JSON.stringify(trigger) !== JSON.stringify(triggerOf(initial));
  const change = {
    ...(draft.name !== initial.name ? { what: draft.name } : {}),
    ...(isTriggerChanged ? { trigger } : {}),
  };
  if (Object.keys(change).length > 0) await editWait(row.id, change);
}

async function saveTool(row: ScheduleRow, draft: FormDraft, initial: FormDraft): Promise<void> {
  const isDay = row.when?.kind === "time_of_day";
  const when = isDay ? draft.time : draft.at;
  // A row changed outside Signal counts as changed: Save re-sends the time to bring both sides to it.
  const isWhenChanged =
    row.when !== null &&
    (when !== (isDay ? initial.time : initial.at) || row.changedOutside !== null);
  const options = changedOptions(row, draft, initial);
  const hasOptions = Object.keys(options).length > 0;
  if (!isWhenChanged && !hasOptions) return;
  await setToolSchedule(row.tool ?? "", row.id, {
    ...(isWhenChanged ? { when } : {}),
    ...(hasOptions ? { options } : {}),
  });
}

async function saveSetup(row: ScheduleRow, draft: FormDraft, initial: FormDraft): Promise<void> {
  // A row changed outside Signal counts as changed: Save re-sends the time to bring both sides to it.
  const isOutside = row.changedOutside !== null;
  if (row.when?.kind === "daily") {
    if (isOutside || draft.times.join(",") !== initial.times.join(","))
      await setSetupWhen(row.tool ?? "", draft.times.join(","));
    return;
  }
  const count = Number(draft.every);
  const minutes = draft.everyUnit === "hours" ? count * MINUTES_PER_HOUR : count;
  if (isOutside || draft.every !== initial.every || draft.everyUnit !== initial.everyUnit)
    await setSetupWhen(row.tool ?? "", `${minutes}min`);
}

/** The field a refusal's words go under: the date for a datetime or a `once` wait, the repeat for an interval. */
function timeFieldOf(row: ScheduleRow, draft: FormDraft): "at" | "every" | "time" {
  if (row.source === "agent") {
    if (draft.schedule === "once") return "at";
    return draft.schedule === "every" ? "every" : "time";
  }
  if (row.when?.kind === "datetime") return "at";
  return row.when?.kind === "interval" ? "every" : "time";
}

/** Saves what changed in `draft` (against `initial`) for `row`; never throws. */
export async function saveForRow(
  row: ScheduleRow,
  draft: FormDraft,
  initial: FormDraft,
): Promise<SaveResult> {
  try {
    if (row.source === "agent") await saveWait(row, draft, initial);
    else if (row.source === "tool") await saveTool(row, draft, initial);
    else await saveSetup(row, draft, initial);
    return { isSaved: true, words: `✓ Saved: ${displayName(row)}`, byField: {} };
  } catch (error) {
    const words = error instanceof Error ? error.message : String(error);
    return {
      isSaved: false,
      words: `✗ Not saved: ${words}`,
      byField: { [timeFieldOf(row, draft)]: words },
    };
  }
}
