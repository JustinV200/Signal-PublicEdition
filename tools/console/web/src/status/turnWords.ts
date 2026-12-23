// Main's state in words, shared by the header (behind `Claude · `) and the
// phone page: `working 0:42 · 2 agents`, `waiting on you`,
// `waiting on 2 agents`, `idle`. Words carry the state everywhere; colour
// never does alone. The state comes from the daemon's agent tree; the clock
// from when the page first saw main working (`busySince`).
import type { AgentNode } from "../api";
import { agentStateLook } from "../agents";
import { formatElapsed } from "../time";

/** How many of main's subagents are running. */
function runningAgents(main: AgentNode): number {
  return main.subagents.filter((sub) => sub.state === "running").length;
}

/** `2 agents`, `1 agent`. */
function agentWords(count: number): string {
  return `${count} ${count === 1 ? "agent" : "agents"}`;
}

/**
 * Main's state as a short phrase at `now` (epoch ms).
 *
 * @param main Main's tree node.
 * @param busySince Epoch ms main was first seen working; null when it isn't.
 */
export function turnWords(main: AgentNode, busySince: number | null, now: number): string {
  const agents = runningAgents(main);
  if (main.state === "working") {
    const clock = formatElapsed(now - (busySince ?? now));
    return agents ? `working ${clock} · ${agentWords(agents)}` : `working ${clock}`;
  }
  if (main.state === "idle" && agents) return `waiting on ${agentWords(agents)}`;
  return agentStateLook(main.state).word;
}
