// Which analysis runs the owner hid from the chamber's list, and the pure rules around it.
// Hiding is display only: this file only ever reads and writes the browser's localStorage,
// so it can never touch a run, a folder or a file.
import type { Run } from "../parse";

const STORAGE_KEY = "signal-console-chamber-hidden-runs";
/** Most ids kept; past it the oldest hides are forgotten (the runs show again). */
export const MAX_HIDDEN = 500;
/** A run id, as the console's server checks it: lowercase words joined by `-`, at most 120 chars. */
const RUN_ID = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const MAX_RUN_ID_CHARS = 120;

type RunIds = readonly Pick<Run, "runId">[];

function isRunId(value: unknown): value is string {
  return typeof value === "string" && value.length <= MAX_RUN_ID_CHARS && RUN_ID.test(value);
}

/** The saved hidden ids; empty when storage is blocked, missing, not JSON or not a list.
 *  Entries that aren't run ids are dropped. */
export function loadHiddenRuns(): ReadonlySet<string> {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null");
    return new Set(Array.isArray(saved) ? saved.filter(isRunId) : []);
  } catch {
    // Storage blocked or not JSON: nothing is hidden.
    return new Set();
  }
}

/** Saves `ids` as a JSON list; blocked storage only means it's forgotten next load. */
export function saveHiddenRuns(ids: readonly string[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(ids));
  } catch {
    // Storage blocked or full: the hide lasts until reload.
  }
}

/** Keeps the ids of runs in `runs` (a deleted run drops out), deduped, newest MAX_HIDDEN. */
function prune(ids: readonly string[], runs: RunIds): string[] {
  const present = new Set(runs.map((run) => run.runId));
  const kept = [...new Set(ids)].filter((id) => present.has(id));
  return kept.slice(-MAX_HIDDEN);
}

/** `hidden` plus `ids`, keeping only ids of runs in `runs`, deduped, the newest MAX_HIDDEN. */
export function withHidden(
  hidden: ReadonlySet<string>,
  ids: readonly string[],
  runs: RunIds,
): string[] {
  return prune([...hidden, ...ids], runs);
}

/** `hidden` without `id`, keeping only ids of runs in `runs`. */
export function withoutHidden(hidden: ReadonlySet<string>, id: string, runs: RunIds): string[] {
  return prune(
    [...hidden].filter((hiddenId) => hiddenId !== id),
    runs,
  );
}

/** The runs split by `hidden`, order kept. An id with no run is ignored, so it is never counted. */
export function splitRuns<T extends Pick<Run, "runId">>(
  runs: readonly T[],
  hidden: ReadonlySet<string>,
): { shown: T[]; hidden: T[] } {
  return {
    shown: runs.filter((run) => !hidden.has(run.runId)),
    hidden: runs.filter((run) => hidden.has(run.runId)),
  };
}

/** The ids of the failed runs among `runs`. */
export function failedIds(runs: readonly Pick<Run, "runId" | "status">[]): string[] {
  return runs.filter((run) => run.status === "failed").map((run) => run.runId);
}
