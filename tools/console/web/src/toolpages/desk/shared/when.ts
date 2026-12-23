// A file's or row's time in words: `14:02` when it is today, else `Mon 13 Oct`.
import { formatClock, formatDayLabel, isSameDay } from "../../../time";

/** `14:02` for today, else the short date; "" when `at` is missing. */
export function whenWords(at: string | null, now: number = Date.now()): string {
  if (!at) return "";
  return isSameDay(at, now) ? formatClock(at) : formatDayLabel(at, now);
}
