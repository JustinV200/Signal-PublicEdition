// The Scheduler tab's status words (ds7 spec 2): `2 blocked` when any schedule can't run
// until the owner acts, else `next <when>` for the soonest scheduled run, else nothing.
import { parseSchedulerView } from "./parse";
import { shortWhen } from "./whenWords";

/**
 * The tab words for the latest `view` data.
 * @param raw The provider's view JSON (anything: bad data reads as no words).
 * @param now The current time in ms (tests pass one).
 */
export function schedulerTabWords(raw: unknown, now = Date.now()): string {
  const rows = parseSchedulerView(raw).rows.flatMap((row) => (row.kind === "row" ? [row] : []));
  const blocked = rows.filter((row) => row.state === "blocked").length;
  if (blocked > 0) return `${blocked} blocked`;
  const times = rows
    .flatMap((row) => (row.nextRun ? [new Date(row.nextRun).getTime()] : []))
    .filter((time) => Number.isFinite(time));
  if (times.length === 0) return "";
  return `next ${shortWhen(new Date(Math.min(...times)), new Date(now))}`;
}
