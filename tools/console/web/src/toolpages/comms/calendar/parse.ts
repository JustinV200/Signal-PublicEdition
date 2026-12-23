// Parses the calendar provider's JSON (`view`, `advanced`) at the page's boundary. Every
// field is untrusted until it passes a check here; an event without a start is dropped, any
// other odd field reads as empty. Titles and calendar names are other people's text.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** `needsAction`, `accepted`, `declined` or `tentative`. */
export type Invite = "needsAction" | "accepted" | "declined" | "tentative";
const INVITES: readonly Invite[] = ["needsAction", "accepted", "declined", "tentative"];

/** One agenda row. A cached row carries no flags: `invite`, `recurring` and `mine` are null. */
export interface AgendaEvent {
  /** An ISO time, or a `YYYY-MM-DD` date for an all-day event. */
  start: string;
  end: string | null;
  allDay: boolean;
  title: string;
  calendar: string;
  invite: Invite | null;
  recurring: boolean | null;
  /** Added by Signal. */
  mine: boolean | null;
}

/** Why the live read failed while the cache is shown. */
export interface LiveError {
  kind: "failed" | "slow";
  words: string;
  fix: string | null;
  command: string | null;
}

/** The last agenda sync (`sync_status.json`). */
export interface SyncStatus {
  isOk: boolean;
  at: string | null;
  message: string | null;
  skipped: string[];
}

/** The calendar page's view. */
export interface CalendarData {
  readAt: string | null;
  isLive: boolean;
  liveError: LiveError | null;
  cacheUpdated: string | null;
  events: AgendaEvent[];
  sync: SyncStatus | null;
}

/** The calendar page's `advanced` data. */
export interface CalendarAdvancedData {
  cachePath: string;
  cacheUpdated: string | null;
  cacheEvents: number;
  syncStatusPath: string;
  sync: SyncStatus | null;
  isSignInSaved: boolean;
  isChangeConfirmed: boolean;
  calendars: { name: string; count: number }[];
}

function parseBool(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function parseEvents(raw: unknown): AgendaEvent[] {
  return dictList(raw)
    .filter((row) => typeof row.start === "string" && row.start !== "")
    .map((row) => ({
      start: stringOr(row.start, ""),
      end: stringOr(row.end, null),
      allDay: row.all_day === true,
      title: stringOr(row.title, ""),
      calendar: stringOr(row.calendar, ""),
      invite: INVITES.find((invite) => invite === row.invite) ?? null,
      recurring: parseBool(row.recurring),
      mine: parseBool(row.mine),
    }));
}

function parseLiveError(raw: unknown): LiveError | null {
  if (!isDict(raw)) return null;
  return {
    kind: raw.kind === "slow" ? "slow" : "failed",
    words: stringOr(raw.words, ""),
    fix: stringOr(raw.fix, null),
    command: stringOr(raw.command, null),
  };
}

function parseSync(raw: unknown): SyncStatus | null {
  if (!isDict(raw)) return null;
  const skipped = Array.isArray(raw.skipped) ? raw.skipped : [];
  return {
    isOk: raw.ok === true,
    at: stringOr(raw.at, null),
    message: stringOr(raw.message, null),
    skipped: skipped.filter((name): name is string => typeof name === "string"),
  };
}

/** The `view` JSON; no events when it isn't the expected object. */
export function parseCalendar(raw: unknown): CalendarData {
  if (!isDict(raw)) {
    return {
      readAt: null,
      isLive: false,
      liveError: null,
      cacheUpdated: null,
      events: [],
      sync: null,
    };
  }
  return {
    readAt: stringOr(raw.read_at, null),
    isLive: raw.source === "google",
    liveError: parseLiveError(raw.live_error),
    cacheUpdated: stringOr(raw.cache_updated, null),
    events: parseEvents(raw.events),
    sync: parseSync(raw.sync),
  };
}

/** The `advanced` JSON; null when there is none (not read yet, or not an object). */
export function parseCalendarAdvanced(raw: unknown): CalendarAdvancedData | null {
  if (!isDict(raw)) return null;
  return {
    cachePath: stringOr(raw.cache_path, ""),
    cacheUpdated: stringOr(raw.cache_updated, null),
    cacheEvents: numberOrNull(raw.cache_events) ?? 0,
    syncStatusPath: stringOr(raw.sync_status_path, ""),
    sync: parseSync(raw.sync),
    isSignInSaved: raw.sign_in_saved === true,
    // On unless the provider says it is off: the safe reading of a missing field.
    isChangeConfirmed: raw.change_confirm !== false,
    calendars: dictList(raw.calendars)
      .filter((row) => typeof row.name === "string")
      .map((row) => ({ name: stringOr(row.name, ""), count: numberOrNull(row.count) ?? 0 })),
  };
}
