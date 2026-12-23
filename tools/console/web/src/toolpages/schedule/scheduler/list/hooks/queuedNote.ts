// The note a Run now shows while its result is awaited; shared by a row and its tool group.
import { formatClock } from "../../../../../time";
import type { ScheduleRow } from "../../data/types";
import type { QueuedRun } from "./useRowActions";

/** What a Run now that has been queued says until a later read brings the run's result. */
const QUEUED_TAIL = "the daemon runs it through its guards";

/** `queued at HH:MM · the daemon runs it through its guards` while a Run now waits for its result; else null. */
export function queuedNote(
  row: ScheduleRow,
  queued: ReadonlyMap<string, QueuedRun>,
): string | null {
  const run = queued.get(row.key);
  if (!run || run.lastAt !== (row.lastRun?.at ?? null)) return null;
  return `queued at ${formatClock(run.at)} · ${QUEUED_TAIL}`;
}
