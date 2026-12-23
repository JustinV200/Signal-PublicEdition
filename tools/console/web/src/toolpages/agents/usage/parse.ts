// Parses the usage provider's JSON (`view` and `advanced`) at the page's boundary:
// every field is untrusted until it passes a check here, and a missing or odd
// field reads as empty rather than throwing.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** One plan window (5-hour or weekly). */
export interface UsageWindowData {
  /** Percent of the window used, as the status line reported it. */
  usedPct: number;
  resetsAt: string;
  /** When the value really last changed; null when the file has no such field. */
  changedAt: string | null;
  /** When a reporter last confirmed the value; null for a window stored before the field. */
  seenAt: string | null;
  /** Who reported it (`claude /usage`, `stream`, `status_line`); null when not stored. */
  source: string | null;
}

/** The newest stored reading, even an expired window's; `window` is `five_hour` or `seven_day`. */
export interface LastReadingData {
  window: string;
  usedPct: number;
  at: string | null;
  source: string;
}

/** The usage page's `view` data. */
export interface UsageViewData {
  hasFile: boolean;
  fiveHour: UsageWindowData | null;
  sevenDay: UsageWindowData | null;
  fableWeek: UsageWindowData | null;
  /** The guard's verdict from `usage check`; null when the tool didn't answer. */
  guard: UsageGuardData | null;
  /** Subagents seen running over every session. */
  agents: number;
  /** Claude sessions those agents belong to. */
  sessions: number;
  updatedAt: string | null;
  lastReading: LastReadingData | null;
}

/** The usage tool's go/pause verdict and the settings behind it. */
export interface UsageGuardData {
  isPaused: boolean;
  reason: string;
  costToday: number;
  /** USD a day when usage is unknown; 0 means no limit. */
  dailyBudget: number;
  pauseWhenUnknown: boolean;
  /** Words for a failed `claude /usage` poll; "" when the last one was fine. */
  pollNote: string;
  /** When the last poll started; null when none has. */
  polledAt: string | null;
}

/** One Claude session the state file knows. */
export interface SeenSession {
  id: string;
  agents: number;
  updatedAt: string | null;
}

/** The usage page's `advanced` data. */
export interface UsageAdvancedData {
  stateFile: string;
  errorsFile: string;
  errorsTail: string[];
  sessions: SeenSession[];
}

function parseWindow(raw: unknown): UsageWindowData | null {
  if (!isDict(raw)) return null;
  const usedPct = numberOrNull(raw.used_pct);
  const resetsAt = stringOr(raw.resets_at, "");
  if (usedPct === null || !resetsAt) return null;
  return {
    usedPct,
    resetsAt,
    changedAt: stringOr(raw.changed_at, null),
    seenAt: stringOr(raw.seen_at, null),
    source: stringOr(raw.source, null),
  };
}

function parseGuard(raw: unknown): UsageGuardData | null {
  if (!isDict(raw) || (raw.verdict !== "go" && raw.verdict !== "pause")) return null;
  const settings = isDict(raw.guard) ? raw.guard : {};
  const poll = isDict(raw.cli_poll) ? raw.cli_poll : {};
  return {
    isPaused: raw.verdict === "pause",
    reason: stringOr(raw.reason, ""),
    costToday: numberOrNull(raw.cost_today_usd) ?? 0,
    dailyBudget: numberOrNull(settings.daily_cost_usd) ?? 0,
    pauseWhenUnknown: settings.pause_when_unknown !== false,
    pollNote: stringOr(poll.note, ""),
    polledAt: stringOr(poll.polled_at, null),
  };
}

function parseLastReading(raw: unknown): LastReadingData | null {
  if (!isDict(raw)) return null;
  const usedPct = numberOrNull(raw.used_pct);
  if (usedPct === null) return null;
  return {
    window: stringOr(raw.window, ""),
    usedPct,
    at: stringOr(raw.at, null),
    source: stringOr(raw.source, "status_line"),
  };
}

/** The `view` JSON; null when it isn't an object. */
export function parseUsageView(raw: unknown): UsageViewData | null {
  if (!isDict(raw)) return null;
  return {
    hasFile: raw.has_file === true,
    fiveHour: parseWindow(raw.five_hour),
    sevenDay: parseWindow(raw.seven_day),
    fableWeek: parseWindow(raw.fable_week),
    guard: parseGuard(raw.guard),
    agents: numberOrNull(raw.agents) ?? 0,
    sessions: numberOrNull(raw.sessions) ?? 0,
    updatedAt: stringOr(raw.updated_at, null),
    lastReading: parseLastReading(raw.last_reading),
  };
}

/** The `advanced` JSON; null when there is none (not read yet, or not an object). */
export function parseUsageAdvanced(raw: unknown): UsageAdvancedData | null {
  if (!isDict(raw)) return null;
  return {
    stateFile: stringOr(raw.state_file, ""),
    errorsFile: stringOr(raw.errors_file, ""),
    errorsTail: Array.isArray(raw.errors_tail)
      ? raw.errors_tail.filter((line): line is string => typeof line === "string")
      : [],
    sessions: dictList(raw.sessions)
      .filter((session) => typeof session.id === "string")
      .map((session) => ({
        id: stringOr(session.id, ""),
        agents: numberOrNull(session.agents) ?? 0,
        updatedAt: stringOr(session.updated_at, null),
      })),
  };
}
