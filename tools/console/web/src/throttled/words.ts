// Throttled mode's words and limits. Pure.
import type { AgentTree, ThrottledMode } from "../api";

/** How many agents may work at once: the server refuses other numbers (routes/controls/throttled_mode.py). */
export const AGENT_BOUNDS: [number, number] = [1, 100];

export const HINT =
  "Only this many agents work at once; main and helpers don't count. The rest wait. Nothing running is stopped.";
export const DAEMON_DOWN = "the sessions daemon isn't answering";

/** `Throttled: 2 at once, 3 waiting`: counts the rows that say they wait, so the two agree. */
export function throttledWords({ on, agents }: ThrottledMode, tree: AgentTree | null): string {
  if (!on) return "Off: any number of agents may work.";
  const waiting = tree?.managers.filter((node) => node.waitsTurn).length ?? 0;
  return `Throttled: ${agents} at once, ${waiting === 0 ? "none" : waiting} waiting`;
}
