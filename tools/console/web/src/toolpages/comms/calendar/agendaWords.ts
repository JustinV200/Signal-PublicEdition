// The calendar page's pure words and grouping (ds4 comms spec 2): events grouped by day,
// whether a row is under way or over, its time words, the tab words and the summary line.
// Every function takes its `now` (epoch ms) so it is testable at any hour.
import {
  dateKeyOf,
  dayHead,
  dayWord,
  clockOf,
  parseLocal,
  quoteOutside,
  weekdayOf,
} from "../shared";
import type { AgendaEvent, CalendarData } from "./parse";

/** One day's events. */
export interface DayGroup {
  key: string;
  /** `Today Mon 15 Dec`, `Tomorrow Tue 16 Dec`, `Thu 18 Dec`. */
  head: string;
  isToday: boolean;
  events: AgendaEvent[];
}

const startMs = (event: AgendaEvent) => parseLocal(event.start).getTime();

/** All-day rows before timed ones, then by start. */
function byDayOrder(a: AgendaEvent, b: AgendaEvent): number {
  if (a.allDay !== b.allDay) return a.allDay ? -1 : 1;
  return startMs(a) - startMs(b);
}

/** The events by local day, earliest day first; days with no event are absent. */
export function groupByDay(events: readonly AgendaEvent[], now: number): DayGroup[] {
  const days = new Map<string, AgendaEvent[]>();
  for (const event of events) {
    const key = dateKeyOf(parseLocal(event.start));
    days.set(key, [...(days.get(key) ?? []), event]);
  }
  const today = dateKeyOf(new Date(now));
  return [...days.entries()]
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .map(([key, rows]) => ({
      key,
      head: dayHead(key, now),
      isToday: key === today,
      events: rows.sort(byDayOrder),
    }));
}

/** `now`, `ended` or null: only today's timed rows are ever either. */
export function eventTiming(event: AgendaEvent, now: number): "now" | "ended" | null {
  if (event.allDay || dateKeyOf(parseLocal(event.start)) !== dateKeyOf(new Date(now))) return null;
  const start = startMs(event);
  const end = event.end ? parseLocal(event.end).getTime() : start;
  if (end <= now) return "ended";
  return start <= now ? "now" : null;
}

/** `09:00–10:00`, `09:00` when there is no end, or `all day`. */
export function whenWords(event: AgendaEvent): string {
  if (event.allDay) return "all day";
  const start = clockOf(event.start);
  return event.end ? `${start}–${clockOf(event.end)}` : start;
}

/**
 * Ask Main's starter for an unanswered invite:
 * `About the invite (10:00 tomorrow) titled "Advising: spring plan" (outside text): `.
 * The title is the sender's text, so it goes in quoted and labelled (quoteOutside).
 */
export function inviteAskText(event: AgendaEvent, now: number): string {
  const when = event.allDay ? "all day" : clockOf(event.start);
  const day = dayWord(dateKeyOf(parseLocal(event.start)), now);
  return `About the invite (${when} ${day}) titled ${quoteOutside(event.title)}: `;
}

/** The tab's words: invites to answer, else the next event (`next 18:30` today, `next Tue`). */
export function calendarTabWords(view: CalendarData, now: number): string {
  const invites = view.events.filter((event) => event.invite === "needsAction").length;
  if (invites > 0) return invites === 1 ? "1 invite" : `${invites} invites`;
  const today = dateKeyOf(new Date(now));
  const upcoming = [...view.events].filter((event) => !event.allDay).sort(byDayOrder);
  const nextToday = upcoming.find(
    (event) => dateKeyOf(parseLocal(event.start)) === today && startMs(event) > now,
  );
  if (nextToday) return `next ${clockOf(nextToday.start)}`;
  const later = [...view.events]
    .filter((event) => dateKeyOf(parseLocal(event.start)) > today)
    .sort((a, b) => startMs(a) - startMs(b))[0];
  return later ? `next ${weekdayOf(later.start)}` : "";
}

/** The sheet's summary line. */
export function calendarSummary(view: CalendarData): string {
  const calendars = new Set(view.events.map((event) => event.calendar)).size;
  const count = view.events.length;
  const read = view.readAt ? clockOf(view.readAt) : "";
  const synced = view.cacheUpdated ? clockOf(view.cacheUpdated) : "";
  return [
    `${count} ${count === 1 ? "event" : "events"} across ${calendars} ${calendars === 1 ? "calendar" : "calendars"}`,
    view.isLive ? `from Google ${read}` : `from the cache ${synced}`,
    ...(synced && view.isLive ? [`the cache the idle board reads synced ${synced}`] : []),
  ].join(" · ");
}
