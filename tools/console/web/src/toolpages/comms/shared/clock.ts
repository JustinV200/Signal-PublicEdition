// Dates and clocks for the comms pages, all in the browser's local time. An all-day
// event's `2026-12-16` is a calendar date, not an instant: `new Date("2026-12-16")`
// reads as UTC midnight, which is the evening before west of Greenwich, so dates
// are built from their parts. Pure (every function takes its `now`).
import { formatClock, isSameDay } from "../../../time";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MS_PER_DAY = 86_400_000;
const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/;

/** `value` (an ISO time or a `YYYY-MM-DD` date) as a local Date. */
export function parseLocal(value: string): Date {
  const parts = DATE_ONLY.exec(value);
  if (!parts) return new Date(value);
  return new Date(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3]));
}

/** `HH:MM` of a time; "" when it isn't one. */
export function clockOf(value: string): string {
  const date = parseLocal(value);
  return Number.isNaN(date.getTime()) ? "" : formatClock(date.getTime());
}

/** The local `YYYY-MM-DD` of `date`: a sortable key for its day. */
export function dateKeyOf(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

/** `Mon 15 Dec`. */
function shortDate(date: Date): string {
  return `${WEEKDAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

/** The weekday word of a time (`Tue`). */
export function weekdayOf(value: string): string {
  return WEEKDAYS[parseLocal(value).getDay()];
}

/** A day's head: `Today Mon 15 Dec`, `Tomorrow Tue 16 Dec`, then `Thu 18 Dec`. */
export function dayHead(key: string, now: number): string {
  const date = parseLocal(key);
  if (key === dateKeyOf(new Date(now))) return `Today ${shortDate(date)}`;
  if (key === dateKeyOf(new Date(now + MS_PER_DAY))) return `Tomorrow ${shortDate(date)}`;
  return shortDate(date);
}

/** A day as a word in a sentence: `today`, `tomorrow` or the weekday (`Thu`). */
export function dayWord(key: string, now: number): string {
  if (key === dateKeyOf(new Date(now))) return "today";
  if (key === dateKeyOf(new Date(now + MS_PER_DAY))) return "tomorrow";
  return WEEKDAYS[parseLocal(key).getDay()];
}

/** `14:02` for a time today, else `Mon 14:02`; "" when it isn't a time. */
export function whenShort(value: string, now: number): string {
  const clock = clockOf(value);
  if (clock === "") return "";
  return isSameDay(parseLocal(value).getTime(), now) ? clock : `${weekdayOf(value)} ${clock}`;
}
