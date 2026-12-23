// The usage page's words, as pure functions of its data: the tab's words, a window's
// three lines, and the agents line. Numbers are always text beside any meter.
import { sourceFrom } from "../../../shell/header/readingWords";
import { formatClock, formatDayClock, formatRelative, toMs } from "../../../time";
import type { LastReadingData, UsageViewData, UsageWindowData } from "./parse";

const MS_PER_MINUTE = 60_000;
const MINUTES_PER_HOUR = 60;
const HOURS_PER_DAY = 24;

/** `no reading since Thu 10 Dec 14:02 (5d ago)`; `no reading yet` with nothing stored. */
export function noReadingLine(last: LastReadingData | null, now: number): string {
  if (!last?.at) return "no reading yet";
  return `no reading since ${formatDayClock(last.at, now)} (${formatRelative(last.at, now)})`;
}

/** The tab's words: the 5-hour window's percent, `no reading` with no file or no window, "" when unreadable. */
export function usageTabWords(view: UsageViewData | null): string {
  if (!view) return "";
  if (!view.hasFile || !view.fiveHour) return "no reading";
  return `${Math.round(view.fiveHour.usedPct)}%`;
}

/** `1 h 20 m`, `2 d 19 h`, `35 m`: how long until `resetsAt`, never negative. */
function untilWords(resetsAt: string, now: number): string {
  const totalMinutes = Math.max(0, Math.round((toMs(resetsAt) - now) / MS_PER_MINUTE));
  const hours = Math.floor(totalMinutes / MINUTES_PER_HOUR);
  const days = Math.floor(hours / HOURS_PER_DAY);
  if (days > 0) return `${days} d ${hours % HOURS_PER_DAY} h`;
  if (hours > 0) return `${hours} h ${totalMinutes % MINUTES_PER_HOUR} m`;
  return `${totalMinutes} m`;
}

export interface WindowWords {
  used: string;
  resets: string;
  /** "" when the file doesn't say when the value last changed. */
  reading: string;
}

/**
 * A window's lines: `42% used`, `resets 14:10 (in 1 h 20 m)` (with the weekday for the
 * weekly window, `resets Thu 09:00 (in 2 d 19 h)`) and `from claude /usage · 12m ago` (the
 * source and the age; `seen 12m ago` when the file names no source).
 */
export function windowWords(window: UsageWindowData, now: number, isWeekly: boolean): WindowWords {
  const clock = formatClock(window.resetsAt);
  const day = isWeekly
    ? `${new Date(toMs(window.resetsAt)).toLocaleDateString(undefined, { weekday: "short" })} `
    : "";
  return {
    used: `${Math.round(window.usedPct)}% used`,
    resets: `resets ${day}${clock} (in ${untilWords(window.resetsAt, now)})`,
    reading: readingWords(window, now),
  };
}

function readingWords(window: UsageWindowData, now: number): string {
  const at = window.seenAt ?? window.changedAt;
  if (!at) return "";
  const age = formatRelative(at, now);
  return window.source ? `${sourceFrom(window.source)} · ${age}` : `seen ${age}`;
}

const plural = (count: number, one: string) => `${count} ${one}${count === 1 ? "" : "s"}`;

/** `5 subagents running across 2 Claude sessions`, singular forms for 1. */
export function agentsLine(view: UsageViewData): string {
  return `${plural(view.agents, "subagent")} running across ${plural(view.sessions, "Claude session")}`;
}
