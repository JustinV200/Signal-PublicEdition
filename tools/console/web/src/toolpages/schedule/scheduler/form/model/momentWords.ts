// A moment in the scheduler's own words (`say_moment`) with the console's clock:
// `Tue 16 Dec 2026, 08:00`. Pure.
import { formatClock } from "../../../../../time";
import { MONTHS, WEEKDAYS } from "../../data/whenWords";

/** `Tue 16 Dec 2026, 08:00` for an ISO time; the text itself when it isn't a time. */
export function momentWords(iso: string): string {
  const when = new Date(iso);
  if (!Number.isFinite(when.getTime())) return iso;
  const day = `${WEEKDAYS[when.getDay()]} ${when.getDate()} ${MONTHS[when.getMonth()]}`;
  return `${day} ${when.getFullYear()}, ${formatClock(when.getTime())}`;
}
