// How a time reads in the Scheduler page's words (ds7 2.2, 4): `next tomorrow 08:00`,
// `last yesterday 08:00`, `since 13:40`, a history row's `Mon 08:00`; and the trigger's own clock
// re-worded to `HH:MM`. All pure: `now` comes in.
// Clocks are `HH:MM` in this zone, the console's time form.
import { formatClock } from "../../../../time";

export const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;
export const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;
const MS_PER_DAY = 86_400_000;
/** A weekday name is unambiguous up to this many days away. */
const WEEKDAY_DAYS = 6;

/** The calendar day of `date` in this zone, as a count of days (for day differences). */
const dayNumber = (date: Date): number =>
  Math.round(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / MS_PER_DAY);

/** `20 Dec 08:00`. */
export const dateClock = (when: Date): string =>
  `${when.getDate()} ${MONTHS[when.getMonth()]} ${formatClock(when.getTime())}`;

/** Whole days from `now`'s day to `when`'s (negative for the past). */
const daysAway = (when: Date, now: Date): number => dayNumber(when) - dayNumber(now);

/** A parseable ISO time as a Date, else null. */
function toDate(iso: string): Date | null {
  const when = new Date(iso);
  return Number.isFinite(when.getTime()) ? when : null;
}

/**
 * `08:00` today, `Tue 08:00` within six days, `20 Dec 08:00` otherwise (the tab's words).
 * @param when The time to word.
 * @param now The current time.
 */
export function shortWhen(when: Date, now: Date): string {
  const clock = formatClock(when.getTime());
  const days = daysAway(when, now);
  if (days === 0) return clock;
  if (days > 0 && days <= WEEKDAY_DAYS) return `${WEEKDAYS[when.getDay()]} ${clock}`;
  return dateClock(when);
}

/** `next 08:00 today`, `next tomorrow 08:00`, `next Tue 08:00`, `next 20 Dec 08:00`. */
export function nextWords(iso: string, now: Date): string {
  const when = toDate(iso);
  if (!when) return "no next run";
  const days = daysAway(when, now);
  const clock = formatClock(when.getTime());
  if (days === 0) return `next ${clock} today`;
  if (days === 1) return `next tomorrow ${clock}`;
  return `next ${shortWhen(when, now)}`;
}

/** `08:00 today`, `yesterday 08:00`, `Mon 08:00`, `7 Dec 08:00` (the last run's time; the row adds `last`). */
export function lastWhen(iso: string, now: Date): string {
  const when = toDate(iso);
  if (!when) return "an unknown time";
  const days = daysAway(when, now);
  const clock = formatClock(when.getTime());
  if (days === 0) return `${clock} today`;
  if (days === -1) return `yesterday ${clock}`;
  if (days < 0 && days >= -WEEKDAY_DAYS) return `${WEEKDAYS[when.getDay()]} ${clock}`;
  return days < 0 ? dateClock(when) : shortWhen(when, now);
}

/** `since 13:40` (today) or `since Mon 13:40`, `since 7 Dec 13:40`. */
export function sinceWords(iso: string, now: Date): string {
  const when = toDate(iso);
  return when ? `since ${historyTime(iso, now)}` : "";
}

/** A history row's time: `13:40` today, `Mon 08:00` within six days, `7 Dec 08:00` older. */
export function historyTime(iso: string, now: Date): string {
  const when = toDate(iso);
  if (!when) return "";
  const days = daysAway(when, now);
  const clock = formatClock(when.getTime());
  if (days === 0) return clock;
  if (days < 0 && days >= -WEEKDAY_DAYS) return `${WEEKDAYS[when.getDay()]} ${clock}`;
  return dateClock(when);
}

const CLOCK_12H = /\b(1[0-2]|0?[1-9]):([0-5]\d) (AM|PM)\b/g;

/** One `8:00 AM` as the console's `08:00`. */
function clock24(_all: string, hour12: string, minute: string, half: string): string {
  const hour = (Number(hour12) % 12) + (half === "PM" ? 12 : 0);
  return `${String(hour).padStart(2, "0")}:${minute}`;
}

/**
 * The scheduler's `8:00 AM` clocks as the console's `HH:MM` (one clock on the page), leaving
 * double-quoted parts (the user's own text, such as a mail match) as typed.
 */
export function consoleClockWords(words: string): string {
  // Splitting on `"` puts the quoted parts at the odd indexes.
  return words
    .split('"')
    .map((part, index) => (index % 2 === 0 ? part.replace(CLOCK_12H, clock24) : part))
    .join('"');
}
