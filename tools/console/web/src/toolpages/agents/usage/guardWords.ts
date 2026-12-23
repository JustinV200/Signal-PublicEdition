// The usage page's guard lines, as pure functions of the guard data. Every state is a
// word ("paused", "going ahead"), never colour alone.
import { formatRelative } from "../../../time";
import type { UsageGuardData } from "./parse";

export const GUARD_DOWN_LINE = "Couldn't ask the usage tool for its guard state.";

export interface GuardLines {
  /** `New agents: going ahead` or `New agents: paused` (shown bold). */
  status: string;
  /** Why it is paused ("" when it isn't, or the tool gave none). */
  reason: string;
  /** `Today's agent cost: $12.34 (budget $150 when usage is unknown)`. */
  cost: string;
  /** What happens with no fresh reading, and where to change it. */
  unknown: string;
  /** The last `claude /usage` poll: why it failed, when it ran, or that none has. */
  poll: string;
}

/** The guard's lines. */
export function guardWords(guard: UsageGuardData, now: number): GuardLines {
  const budget =
    guard.dailyBudget > 0 ? `budget $${guard.dailyBudget} when usage is unknown` : "no budget set";
  const rule = guard.pauseWhenUnknown ? "pause new agents" : "go by today's cost";
  return {
    status: `New agents: ${guard.isPaused ? "paused" : "going ahead"}`,
    reason: guard.reason,
    cost: `Today's agent cost: $${guard.costToday.toFixed(2)} (${budget})`,
    unknown: `When usage is unknown: ${rule}. Change this in Settings.`,
    poll: pollWords(guard, now),
  };
}

function pollWords(guard: UsageGuardData, now: number): string {
  if (guard.pollNote) return guard.pollNote;
  if (!guard.polledAt) return "No /usage poll has run yet.";
  return `Last /usage poll ${formatRelative(guard.polledAt, now)}.`;
}
