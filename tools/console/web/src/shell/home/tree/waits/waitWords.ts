// The words of a wait line under an agent in Home's tree (ds1 4.2, plan decision 16): `next check
// 14:05` for a wait the daemon polls, `since 13:40` for one that waits on an event. A time on
// another day carries its weekday (`next check Tue 14:05`). Pure: `now` comes in.
// A one-function overlap with the Scheduler page's whenWords: the shell never imports a tool
// page's internals, so these few lines are written here from `time/formatClock`.
import { formatClock } from "../../../../time";
import type { Wait } from "../../../../api/scheduler";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;

/** `14:05` on `now`'s day, else `Tue 14:05` (this zone's clock). */
function clockWords(iso: string, now: Date): string {
  const when = new Date(iso);
  if (!Number.isFinite(when.getTime())) return "";
  const clock = formatClock(when.getTime());
  const isToday = when.toDateString() === now.toDateString();
  return isToday ? clock : `${WEEKDAYS[when.getDay()]} ${clock}`;
}

/** The wait's `what` and the tail after it (`next check 14:05`, `since 13:40`, or ""). */
export function waitLine(wait: Wait, now: Date): { what: string; tail: string } {
  if (wait.nextCheck)
    return { what: wait.what, tail: `next check ${clockWords(wait.nextCheck, now)}` };
  if (wait.since) return { what: wait.what, tail: `since ${clockWords(wait.since, now)}` };
  return { what: wait.what, tail: "" };
}
