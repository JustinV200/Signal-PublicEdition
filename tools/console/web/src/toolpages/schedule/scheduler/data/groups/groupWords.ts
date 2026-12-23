// The words and button plan of a tool group (G1 plan, decisions 4 and 7). Pure: the clock comes in
// as a parameter. Group buttons are client-side fan-out over the existing per-row verbs.
import { displayName } from "../rowWords";
import type { ScheduleRow } from "../types";
import { nextWords } from "../whenWords";
import type { GroupSummary, ToolGroup } from "./groupModel";

export const NO_PAUSE_REASON = "none of its parts can be paused here";
export const NO_REMOVE_REASON = "none of its parts can be removed here";

/** `1 part`, `4 parts`. */
export const partsWord = (count: number): string => `${count} ${count === 1 ? "part" : "parts"}`;

/** `next tomorrow 09:25`, `starts at logon`, or `no next run`. */
export function groupNextWords(summary: GroupSummary, now: Date): string {
  if (summary.nextRun) return nextWords(summary.nextRun, now);
  return summary.isAllLogon ? "starts at logon" : "no next run";
}

/** `4 parts · next tomorrow 09:25`. */
export function groupLineTwo(summary: GroupSummary, now: Date): string {
  return `${partsWord(summary.partCount)} · ${groupNextWords(summary, now)}`;
}

/** `1 paused` / `2 failing` / `1 changed outside Signal`; null for 0. */
export function countWords(
  count: number,
  word: "paused" | "failing" | "changed outside Signal",
): string | null {
  return count > 0 ? `${count} ${word}` : null;
}

export interface GroupPlan {
  /** The one part Run now runs, when exactly one part can run now; else null. */
  runPart: ScheduleRow | null;
  pauseVerb: "pause" | "resume";
  pauseTargets: ScheduleRow[];
  /** Why Pause all is off (no targets), else undefined. */
  pauseReason: string | undefined;
  removeTargets: ScheduleRow[];
  removeReason: string | undefined;
}

/** What the group's buttons do. */
export function groupPlan(group: ToolGroup): GroupPlan {
  const { parts } = group;
  const runnable = parts.filter((part) => part.canRunNow);
  const pausable = parts.filter((part) => part.canPause);
  const running = pausable.filter((part) => part.state !== "paused");
  // Pause all while anything can still be paused; Resume all once every pausable part is paused.
  const pauseVerb = running.length === 0 && pausable.length > 0 ? "resume" : "pause";
  const pauseTargets = pauseVerb === "pause" ? running : pausable;
  const removeTargets = parts.filter((part) => part.canRemove);
  return {
    runPart: runnable.length === 1 ? (runnable[0] ?? null) : null,
    pauseVerb,
    pauseTargets,
    pauseReason: pauseTargets.length === 0 ? NO_PAUSE_REASON : undefined,
    removeTargets,
    removeReason: removeTargets.length === 0 ? NO_REMOVE_REASON : undefined,
  };
}

/** `"a"`, `"a" and "b"`, `"a", "b" and "c"`. */
export function quotedNames(rows: readonly ScheduleRow[]): string {
  const names = rows.map((row) => `"${displayName(row)}"`);
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** The Remove question: what goes, what each removal stops, what stays. */
export function groupRemoveQuestion(group: ToolGroup, targets: readonly ScheduleRow[]): string {
  const total = group.parts.length;
  const lead =
    targets.length === total
      ? `Remove all ${partsWord(total)} of "${group.title}"?`
      : `Remove ${targets.length} of the ${partsWord(total)} of "${group.title}"?`;
  const impacts = [...new Set(targets.map((row) => row.removeImpact).filter(Boolean))];
  const stay = total - targets.length;
  return [
    lead,
    `It removes ${quotedNames(targets)}.`,
    ...impacts,
    stay > 0 ? `${stay} can't be removed and stay${stay === 1 ? "s" : ""}.` : "",
    targets.some((row) => row.source === "setup")
      ? "Setup tasks can be set up again from their rows."
      : "",
  ]
    .filter(Boolean)
    .join(" ");
}
