// A row's words and marks (ds7 2.2, 2.3): the state, source and result looks, the name, line 2
// (trigger, how it's checked, next run, since) and line 3 (last run, action, who made it), and
// the Blocked or Missing caption. Pure: the clock and the agent names come in as parameters.
import type { MarkShape } from "../../../../ui";
import { actionWords, madeByWords } from "./actionWords";
import type { NameOf } from "./actionWords";
import type { RowState, RunResult, ScheduleRow, SourceKind } from "./types";
import { lastWhen, nextWords, sinceWords } from "./whenWords";

/** A tone is how the mark and word are tinted; the word and mark carry the state without it. */
export type Tone = "ok" | "warn" | "error" | "off";

/** How each state shows: its mark, tint and word (ds7 2.3). */
export const STATE_LOOK: Record<RowState, { shape: MarkShape; tone: Tone; word: string }> = {
  scheduled: { shape: "disc", tone: "ok", word: "Scheduled" },
  watching: { shape: "half", tone: "ok", word: "Watching" },
  paused: { shape: "square", tone: "off", word: "Paused" },
  blocked: { shape: "diamond", tone: "warn", word: "Blocked" },
  ended: { shape: "check", tone: "off", word: "Ended" },
  missing: { shape: "cross", tone: "error", word: "Missing" },
  on: { shape: "disc", tone: "ok", word: "On" },
  notRunning: { shape: "ring", tone: "off", word: "Not running" },
};

/** The source marks: never tinted by state (the row draws them in `--fg-2`). */
export const SOURCE_SHAPE: Record<SourceKind, MarkShape> = {
  scheduler: "clock",
  agent: "bubble",
  tool: "hexagon",
  setup: "grid",
};

/** A run result's mark and word. */
export const RESULT_LOOK: Record<RunResult, { shape: MarkShape; word: string; isBad: boolean }> = {
  ran: { shape: "check", word: "ran", isBad: false },
  ok: { shape: "check", word: "ok", isBad: false },
  skipped: { shape: "ring", word: "skipped", isBad: false },
  failed: { shape: "cross", word: "failed", isBad: true },
  missed: { shape: "square", word: "missed", isBad: false },
};

/** The word in the label column: Scheduler, the agent's name, the tool's page name, Setup. */
export function sourceWord(row: ScheduleRow, nameOf: NameOf): string {
  if (row.source === "agent") return nameOf(row.agent ?? "");
  if (row.source === "setup") return "Setup";
  return row.sourceLabel || "Scheduler";
}

/** Line 1's name: the item's name, else its trigger words (an unnamed item). */
export const displayName = (row: ScheduleRow): string => row.name || row.triggerWords;

/** Whether line 1 already says the trigger words (an unnamed row), so line 2 leaves them out. */
export const isNamedByTrigger = (row: ScheduleRow): boolean => row.name === "";

const NO_NEXT_RUN = "no next run";
/** States that read no `no next run`: they have no fixed time by nature. */
const NO_TIME_STATES: ReadonlySet<RowState> = new Set(["watching", "missing"]);

/** Line 2's parts, joined by ` · `: trigger, how it's checked, next run, since. */
export function lineTwo(row: ScheduleRow, now: Date): string[] {
  if (row.state === "ended" && row.source === "agent" && row.itemId === null) {
    return [`Ended · ${row.endedWords ?? "its schedule is gone"}`];
  }
  const parts: string[] = [];
  if (!isNamedByTrigger(row) && row.triggerWords) parts.push(row.triggerWords);
  if (row.checkedWords) parts.push(row.checkedWords);
  if (row.nextRun) parts.push(nextWords(row.nextRun, now));
  else if (!row.isLogon && !NO_TIME_STATES.has(row.state)) parts.push(NO_NEXT_RUN);
  if (row.state === "ended" && row.endedWords) parts.push(row.endedWords);
  if (row.since) parts.push(sinceWords(row.since, now));
  return parts;
}

/** Line 3's parts. `result` is null for a run with no result, or no run yet. */
export interface LineThree {
  /** `last 08:00 today`, or `never run yet` / `never fired` (a wait). */
  when: string;
  result: { shape: MarkShape; word: string; isBad: boolean } | null;
  /** The result's reason (or a contract row's detail); "" for none. */
  reason: string;
  /** `prompt to Main`; null for rows with no action of their own. */
  action: string | null;
  madeBy: string | null;
}

/** Line 3, or null for a logon task (its state word says it). */
export function lineThree(row: ScheduleRow, now: Date, nameOf: NameOf): LineThree | null {
  if (row.isLogon) return null;
  const isWait = row.source === "agent";
  const last = row.lastRun;
  const action = row.item ? actionWords(row.item.action, nameOf) : null;
  const madeBy = row.item && !isWait ? madeByWords(row.item.createdBy, nameOf) : null;
  if (!last) {
    return {
      when: isWait ? "never fired" : "never run yet",
      result: null,
      reason: "",
      action,
      madeBy,
    };
  }
  return {
    when: `last ${lastWhen(last.at, now)}`,
    result: last.result ? RESULT_LOOK[last.result] : null,
    reason: last.reason,
    action,
    madeBy,
  };
}

/** The 600 caption under a Blocked, Missing or changed-outside-Signal row, or a paused logon task, else null. */
export function captionOf(row: ScheduleRow): string | null {
  if (row.isLogon && row.state === "paused") {
    return "won't start at your next login; it keeps running now";
  }
  if (row.state === "blocked") {
    return "Approve the allowed commands in Advanced; every run is skipped until then.";
  }
  if (row.state === "missing") {
    return "The task is gone: Set up again puts it back.";
  }
  if (row.changedOutside) {
    return `Changed outside Signal: ${row.changedOutside}. Edit and Save sets one time everywhere.`;
  }
  return null;
}

/** The Remove confirm's words: what it stops (the row's impact), and for setup that it can come back. */
export function removeQuestion(row: ScheduleRow): string {
  const effect = row.removeImpact || "It won't run again.";
  const comeBack = row.source === "setup" ? " You can set it up again from this row." : "";
  return `Remove "${displayName(row)}"? ${effect}${comeBack}`;
}
