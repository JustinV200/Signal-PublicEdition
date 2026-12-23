// The calendar page's canned view and advanced data (mock-comms.mjs), from the mockup's
// agenda: today (one over, one under way, one to come), tomorrow (an all-day row and an
// invite), Thursday and Saturday. Times follow the clock so `now` and `ended` work at any
// hour (the "now" event spans the current hour). Scenarios (--comms): `clean` (no skipped
// calendar), `cal-down` (Google failed, the cache is shown), `cal-slow` (Google was slow).
import { dateOnly, minutesAgo, todayAt } from "./comms-data.mjs";

const timed = (days, startHour, endHour, title, calendar, extra = {}) => ({
  start: todayAt(startHour, 0, days),
  end: todayAt(endHour, 0, days),
  all_day: false,
  title,
  calendar,
  invite: null,
  recurring: false,
  mine: false,
  ...extra,
});
const allDay = (days, title, calendar, extra = {}) => ({
  start: dateOnly(days),
  end: null,
  all_day: true,
  title,
  calendar,
  invite: null,
  recurring: false,
  mine: false,
  ...extra,
});

/** Events: "ended" is some hours back, "now" spans the current hour, "later" is ahead. */
function agenda() {
  const hour = new Date().getHours();
  const back = Math.max(0, hour - 4);
  return [
    timed(0, back, back + 1, "Team standup", "Alex"),
    timed(0, hour, Math.min(23, hour + 1), "Website team", "Alex", { mine: true }),
    timed(0, Math.min(22, hour + 3), 23, "Gym", "Alex", { recurring: true }),
    allDay(1, "Public holiday", "Work"),
    timed(1, 10, 11, "Planning: next quarter", "Work", { invite: "needsAction" }),
    timed(3, 9, 11, "Quarterly review", "Alex"),
    allDay(6, "Flight home", "Alex", { mine: true }),
    timed(6, 19, 21, "Family dinner", "Family", { invite: "accepted" }),
  ];
}

/** The cache's rows: no invite, repeat or `mine` flags. */
const cached = (events) => events.map((e) => ({ ...e, invite: null, recurring: null, mine: null }));

/** The view JSON for a scenario (`isEmpty`: nothing in 14 days). */
export function calendarView(scenario, isEmpty) {
  const events = isEmpty ? [] : agenda();
  const isLive = scenario !== "cal-down" && scenario !== "cal-slow";
  const skipped = scenario === "clean" ? [] : ["Family"];
  let liveError = null;
  if (scenario === "cal-down") {
    liveError = {
      kind: "failed",
      words: "the sign-in has expired (Re-run calendar add)",
      fix: "Sign in again; the cached agenda is shown meanwhile.",
      command: "uv run --project tools/calendar --frozen --no-sync calendar add",
    };
  }
  if (scenario === "cal-slow") {
    liveError = { kind: "slow", words: "Google didn't answer in 20 s", fix: null, command: null };
  }
  return {
    read_at: minutesAgo(1),
    source: isLive ? "google" : "cache",
    live_error: liveError,
    cache_updated: minutesAgo(4),
    events: isLive ? events : cached(events),
    sync: { ok: true, at: minutesAgo(4), message: null, skipped },
    cache_events: events.length,
  };
}

/** The advanced JSON. */
export function calendarAdvanced(scenario) {
  const skipped = scenario === "clean" ? [] : ["Family"];
  return {
    cache_path: "tools/calendar/.state/agenda.json",
    cache_updated: minutesAgo(4),
    cache_events: 8,
    sync_status_path: "tools/calendar/.state/sync_status.json",
    sync: { ok: true, at: minutesAgo(4), message: null, skipped },
    sign_in_saved: true,
    change_confirm: true,
    calendars: [
      { name: "Alex", count: 5 },
      { name: "Work", count: 2 },
      { name: "Family", count: 1 },
    ],
  };
}
