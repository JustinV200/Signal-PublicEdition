// The run settings' words, pure: the collapsed summary line, the next-run line with the reason
// when none is planned, a note's time and the model's recommended pick. Times and day words
// that come from the server are used as sent.
import { dayTimeWords } from "../jobhuntWords";
import type { ModelRow, RunSettingsView } from "./parseRunSettings";

const NO_TASK = "no scheduled task: register it with Run setup again";
const TASK_OFF = "the task is off: turn it on in Settings > Tools";
const TASK_UNKNOWN = "the scheduled task couldn't be read";
const RECOMMENDED = /\(recommended\)$/;

/** The names `show` calls missing that are filled in on the page's Settings form. */
const SETTINGS_FORM_NAMES = ["account email", "base resume"];

/** `account email (in Settings); field, roles (in Run settings below)`. */
export function missingWords(missing: readonly string[]): string {
  const inForm = missing.filter((name) => SETTINGS_FORM_NAMES.includes(name));
  const inPanel = missing.filter((name) => !inForm.includes(name));
  return [
    inForm.length > 0 && `${inForm.join(", ")} (in Settings)`,
    inPanel.length > 0 && `${inPanel.join(", ")} (in Run settings below)`,
  ]
    .filter(Boolean)
    .join("; ");
}

/** Why nothing is planned: paused first, then the task's state, else nothing in the next days. */
export function noRunReason(task: string, isPaused: boolean): string {
  if (isPaused) return "paused";
  if (task === "missing") return NO_TASK;
  if (task === "off") return TASK_OFF;
  if (task === "unknown") return TASK_UNKNOWN;
  return "no run in the next 8 days";
}

const noRunWhy = (view: RunSettingsView) => noRunReason(view.task, Boolean(view.words.pause));

/** `next run Tue 9:00 AM` as a lowercase phrase, or `no run planned: <why>`. */
export function nextRunPhrase(view: RunSettingsView, now: number = Date.now()): string {
  if (view.nextRun) return `next run ${dayTimeWords(view.nextRun, now)}`;
  return `no run planned: ${noRunWhy(view)}`;
}

/** The line under the form: `Next run: Tue 9:00 AM` or `no run planned: <why>`. */
export function nextRunLine(view: RunSettingsView, now: number = Date.now()): string {
  if (view.nextRun) return `Next run: ${dayTimeWords(view.nextRun, now)}`;
  return nextRunPhrase(view, now);
}

/**
 * The closed panel's line: `5 jobs a run · Every day at 9:00 AM · next run Tue 9:00 AM · opus`,
 * with `1 warning inside` first when there is one, since the panel hides it.
 */
export function summaryLine(view: RunSettingsView, now: number = Date.now()): string {
  const { perRun, model } = view.settings.run;
  const jobs = `${perRun} ${perRun === 1 ? "job" : "jobs"} a run`;
  const count = view.words.warnings.length;
  const warned = count > 0 && `${count} ${count === 1 ? "warning" : "warnings"} inside`;
  const parts = [
    warned,
    jobs,
    view.words.schedule,
    nextRunPhrase(view, now),
    model,
    view.words.pause,
  ];
  return parts.filter(Boolean).join(" · ");
}

/** `Dec 15, 2:03 PM` for a note's local `YYYY-MM-DDTHH:MM:SS`. */
export function noteWhen(at: string): string {
  const when = new Date(at);
  if (Number.isNaN(when.getTime())) return at;
  return when.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** The model the server recommends (its label ends `(recommended)`), or null. */
export function recommendedModel(models: readonly ModelRow[]): string | null {
  return models.find((row) => RECOMMENDED.test(row.label))?.value ?? null;
}

/** `YYYY-MM-DD` for tomorrow in the browser's zone (the earliest a pause may end). */
export function tomorrowIso(now: number = Date.now()): string {
  const tomorrow = new Date(now);
  tomorrow.setDate(tomorrow.getDate() + 1);
  return tomorrow.toLocaleDateString("en-CA");
}
