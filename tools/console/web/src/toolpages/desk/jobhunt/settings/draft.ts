// The run settings form's pure draft helpers: edits to the draft (times, days, steppers, chips),
// what is wrong with a draft, and the body Save sends. A helper that can't make the change
// (a duplicate time, the last time or day) returns the draft as it was; the panel says why.
import type { Limits, SettingsBlocks } from "./parseRunSettings";

export type Draft = SettingsBlocks;

/** The first time offered by `Add a time`. */
const FIRST_NEW_HOUR = 9;
const HOURS_PER_DAY = 24;
/** A chip may not hold control characters or `;` (the run context joins chips with `; `). */
const BAD_CHIP_CHARS = /[\x00-\x1f\x7f;]/;

const sorted = (times: readonly string[]) => [...times].sort();
const hhmm = (hour: number) => `${String(hour).padStart(2, "0")}:00`;

/** The first whole hour from 09:00 on (wrapping) that `times` doesn't hold; "" when all 24 are. */
export function freeTime(times: readonly string[]): string {
  for (let step = 0; step < HOURS_PER_DAY; step += 1) {
    const at = hhmm((FIRST_NEW_HOUR + step) % HOURS_PER_DAY);
    if (!times.includes(at)) return at;
  }
  return "";
}

/** Adds `at`; refuses a duplicate, an empty time or a list already at `max`. */
export function addTime(draft: Draft, at: string, max: number): Draft {
  const { times } = draft.schedule;
  if (!at || times.includes(at) || times.length >= max) return draft;
  return { ...draft, schedule: { ...draft.schedule, times: [...times, at] } };
}

/** Replaces the time at `index` (a duplicate is allowed in the draft: `problemOf` names it). */
export function setTime(draft: Draft, index: number, at: string): Draft {
  const times = draft.schedule.times.map((time, i) => (i === index ? at : time));
  return { ...draft, schedule: { ...draft.schedule, times } };
}

/** Drops the time at `index`; refuses to drop the last one. */
export function removeTime(draft: Draft, index: number): Draft {
  const { times } = draft.schedule;
  if (times.length <= 1) return draft;
  return {
    ...draft,
    schedule: { ...draft.schedule, times: times.filter((_, i) => i !== index) },
  };
}

/** Turns `day` on or off, keeping the week's order; refuses to turn the last day off. */
export function toggleDay(draft: Draft, day: string, week: readonly string[]): Draft {
  const { days } = draft.schedule;
  const next = days.includes(day) ? days.filter((d) => d !== day) : [...days, day];
  if (next.length === 0) return draft;
  const ordered = week.filter((d) => next.includes(d));
  return { ...draft, schedule: { ...draft.schedule, days: ordered } };
}

/** Words for text that can't be a chip (the list's existing chips given), or null. */
export function chipProblem(
  text: string,
  existing: readonly string[],
  limits: Limits,
): string | null {
  const clean = text.trim();
  if (clean.length > limits.chipChars) return `at most ${limits.chipChars} characters`;
  if (BAD_CHIP_CHARS.test(clean)) return "no semicolons or control characters";
  if (existing.some((chip) => chip.toLowerCase() === clean.toLowerCase()))
    return "already in the list";
  return null;
}

/** Words for what stops this draft saving (a duplicate or empty time, a bad range), or null. */
export function problemOf(draft: Draft): string | null {
  const { mode, times, start, end } = draft.schedule;
  if (BAD_CHIP_CHARS.test(draft.work?.field.trim() ?? ""))
    return "the field can't hold semicolons or control characters";
  if (mode === "times") {
    if (times.includes("")) return "every time needs a value";
    if (new Set(times).size !== times.length) return "the same time is listed twice";
    return null;
  }
  if (!start || !end) return "the first and last run need a time";
  return start < end ? null : "the first run must be before the last run";
}

/** The draft as the server's keys, with the times sorted so equal drafts compare equal. */
function asBody(draft: Draft) {
  const { schedule: s, pause: p, run: r, work, scan } = draft;
  return {
    schedule: {
      mode: s.mode,
      times: sorted(s.times),
      days: s.days,
      every_hours: s.everyHours,
      start: s.start,
      end: s.end,
    },
    pause: { paused: p.paused, until: p.until },
    run: {
      per_run: r.perRun,
      search_rounds: r.searchRounds,
      model: r.model,
      locations: r.locations,
      roles: r.roles,
      ...(work && { field: work.field, level: work.level, sources: work.sources }),
    },
    ...(scan && {
      scan: {
        title_words: scan.titleWords,
        exclude_words: scan.excludeWords,
        searches: scan.searches,
      },
    }),
  };
}

/**
 * The Save body (the blocks, the server's key names), or null when `draft` is `saved`.
 * `force` always sends it (a broken config file is only rewritten by a save).
 */
export function toBody(
  draft: Draft,
  saved: Draft,
  force = false,
): ReturnType<typeof asBody> | null {
  const body = asBody(draft);
  return !force && JSON.stringify(body) === JSON.stringify(asBody(saved)) ? null : body;
}
