// The job hunt page's words, pure: the tab, an application's kind and look, day words, the run
// line, the Run now / Stop run choice and the last-7-days summary.
import { formatClock, isSameDay } from "../../../time";
import type { MarkShape } from "../../../ui";
import type { JobhuntView } from "./parse";

export type AppKind =
  "applied" | "partial" | "flagged" | "needs-info" | "skipped" | "failed" | "other";

const MS_PER_DAY = 86_400_000;
const WEEK_DAYS = 7;
const NO_TASK = "no scheduled task: register it with Run setup again";
const TASK_OFF = "the task is off: turn it on in Settings > Tools";
const SKIP_REASONS: Record<string, string> = {
  "skipped-needs-account": "needs account",
  "skipped-captcha": "CAPTCHA",
  "skipped-owner-applied": "you applied",
};
/** The kinds `last7` counts, in the order the line words them. */
const LAST7_KINDS: readonly (readonly [string, string])[] = [
  ["applied", "applied"],
  ["partial", "partial"],
  ["flagged", "flagged"],
  ["skipped", "skipped"],
  ["failed", "failed"],
  ["needs-info", "needs info"],
];

/** The tab's words: `running`, else `2 applied today`, else "". */
export function jobhuntTabWords(view: JobhuntView): string {
  if (view.run.state === "going") return "running";
  const today = view.applications.appliedToday;
  return today > 0 ? `${today} applied today` : "";
}

/** The kind a status falls in (`skipped-captcha` is `skipped`). */
export function appKind(status: string): AppKind {
  if (status.startsWith("skipped")) return "skipped";
  if (status.startsWith("flagged")) return "flagged";
  const exact: AppKind[] = ["applied", "partial", "needs-info", "failed"];
  return exact.find((kind) => kind === status) ?? "other";
}

/** `needs account`, `CAPTCHA`, `you applied` for a skip; null for anything else. */
export function skipReason(status: string): string | null {
  return SKIP_REASONS[status] ?? null;
}

/** The mark and word for a status (the raw status for a kind the page doesn't know). */
export function appLook(status: string): { shape: MarkShape; word: string } {
  switch (appKind(status)) {
    case "applied":
      return { shape: "check", word: "applied" };
    case "partial":
      return { shape: "half", word: "partial" };
    case "flagged":
      return { shape: "diamond", word: "flagged" };
    case "needs-info":
      return { shape: "ring", word: "needs info" };
    case "skipped":
      return { shape: "ring", word: "skipped" };
    case "failed":
      return { shape: "cross", word: "failed" };
    default:
      return { shape: "ring", word: status };
  }
}

/** `today`, the weekday for the six days before, else the ISO date. Both are `YYYY-MM-DD`. */
export function dayWords(date: string, today: string): string {
  const then = Date.parse(`${date}T00:00:00Z`);
  const days = Math.round((Date.parse(`${today}T00:00:00Z`) - then) / MS_PER_DAY);
  if (days === 0) return "today";
  if (days > 0 && days < WEEK_DAYS) {
    return new Date(then).toLocaleDateString("en-US", { weekday: "short", timeZone: "UTC" });
  }
  return date;
}

/** `20:00` for a time today, else `Thu 09:00`. */
export function dayTimeWords(at: string, now: number): string {
  if (isSameDay(at, now)) return formatClock(at);
  const weekday = new Date(at).toLocaleDateString("en-US", { weekday: "short" });
  return `${weekday} ${formatClock(at)}`;
}

/** status.ps1's `YYYY-MM-DD HH:MM` (local) as a string Date.parse reads as local time. */
const runTime = (at: string) => at.replace(" ", "T");

/** The summary line: the mark, the state word and the rest (times and the run's count). */
export interface RunLineWords {
  shape: MarkShape;
  word: string;
  rest: string;
}

const joined = (parts: (string | null)[]) => parts.filter(Boolean).join(" · ");

/** The run line for the view; `now` is a time in ms (tests pass one). */
export function runLine(view: JobhuntView, now: number = Date.now()): RunLineWords {
  const { run, task, applications } = view;
  const at = run.at === null ? null : runTime(run.at);
  const time = at && dayTimeWords(at, now);
  const next =
    task?.state === "on" && task.nextRun ? `next run ${dayTimeWords(task.nextRun, now)}` : null;
  // shortcut: the CSV's date is a day, so "applied in this run" is today's applied rows; a run
  // that crosses midnight or follows another run the same day is miscounted. Upgrade if the
  // runner ever writes a run id per row.
  const applied = applications.appliedToday;
  const count = at && isSameDay(at, now) ? `${applied} applied` : null;
  const afterRun = joined([time, count, next]);
  switch (run.state) {
    case "going":
      return {
        shape: "triangle",
        word: "a run is going",
        rest: joined([time && `started ${time}`, `${applied} applied so far`]),
      };
    case "finished":
      return { shape: "check", word: "last run finished", rest: afterRun };
    case "stopped":
      return { shape: "square", word: "last run stopped by you", rest: afterRun };
    case "failed":
      return { shape: "cross", word: "last run failed", rest: afterRun };
    case "none":
      return { shape: "ring", word: "no run yet", rest: joined([next]) };
    default:
      return { shape: "half", word: "couldn't read the run state", rest: run.words };
  }
}

/** What the run line's button is. */
export type RunButton = { kind: "stop" } | { kind: "run"; disabledReason?: string };

/** Stop while a run goes, else Run now (off, with its reason, when the task can't start). */
export function runButton(view: JobhuntView): RunButton {
  if (view.run.state === "going") return { kind: "stop" };
  const { task, taskError } = view;
  if (task === null) {
    const why = taskError ? `: ${taskError}` : "";
    return { kind: "run", disabledReason: `couldn't read the scheduled task${why}` };
  }
  if (task.state === "missing") return { kind: "run", disabledReason: NO_TASK };
  if (task.state === "off") return { kind: "run", disabledReason: TASK_OFF };
  return task.isRunning ? { kind: "run", disabledReason: "a run is going" } : { kind: "run" };
}

/** `last 7 days: 3 applied · 1 partial` (zero counts left out). */
export function last7Words(last7: Record<string, number>): string {
  const parts = LAST7_KINDS.filter(([kind]) => (last7[kind] ?? 0) > 0).map(
    ([kind, word]) => `${last7[kind]} ${word}`,
  );
  return `last 7 days: ${parts.length > 0 ? parts.join(" · ") : "none"}`;
}
