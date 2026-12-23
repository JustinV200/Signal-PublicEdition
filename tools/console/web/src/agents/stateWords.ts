// An agent's or subagent's state as a word, a shape and a tone. The word
// carries the state; the shape repeats it for a glance, and the tone (a
// colour class) only repeats the two, so nothing relies on colour alone.
import type { AgentNode, AgentState } from "../api";
import { formatDayClock } from "../time";
import type { MarkShape } from "../ui";

/** The colour a state is drawn in: a class in agents.module.css (`attention`: on the approval card's fill). */
export type StateTone = "working" | "waiting" | "quiet" | "error" | "attention";

export interface StateLook {
  word: string;
  shape: MarkShape;
  tone: StateTone;
}

const AGENT_STATES: Record<AgentState, StateLook> = {
  working: { word: "working", shape: "triangle", tone: "working" },
  awaiting_permission: { word: "waiting on you", shape: "diamond", tone: "waiting" },
  asking: { word: "asking", shape: "diamond", tone: "waiting" },
  idle: { word: "idle", shape: "ring", tone: "quiet" },
  stopped: { word: "stopped", shape: "square", tone: "quiet" },
  error: { word: "error", shape: "cross", tone: "error" },
  unknown: { word: "unknown", shape: "dashedRing", tone: "quiet" },
};

const SUBAGENT_STATES: Record<string, StateLook> = {
  running: { word: "working", shape: "triangle", tone: "working" },
  done: { word: "done", shape: "check", tone: "quiet" },
  failed: { word: "failed", shape: "cross", tone: "error" },
  stopped: { word: "stopped", shape: "square", tone: "quiet" },
};

/** An agent's state; main missing from the tree reads as stopped. */
export function agentStateLook(state: AgentState | null): StateLook {
  return AGENT_STATES[state ?? "stopped"];
}

/** An agent throttled mode holds back: its last turn's idle or error would mislead. */
const WAITS_TURN: StateLook = { word: "waiting for a turn", shape: "clock", tone: "quiet" };

/** An agent's state from its node: `waiting for a turn` goes before the state itself. */
export function agentLook(node: AgentNode | null): StateLook {
  return node?.waitsTurn ? WAITS_TURN : agentStateLook(node?.state ?? null);
}

/**
 * The look of an inactive manager (the daemon's roll-up): `inactive · idle since today 09:12`
 * with a clock shape; null for main, an active manager, or a node the daemon didn't roll up.
 * It replaces the plain state word, so a row says `inactive`, never just a quieter colour.
 *
 * @param now Epoch ms, for `today` and `yesterday`.
 */
export function activityLook(node: AgentNode, now: number): StateLook | null {
  if (node.activity !== "inactive") return null;
  // The daemon's local time has a space; the T makes every browser read it as local time.
  const at = node.idleSince?.replace(" ", "T");
  const since = at ? ` · idle since ${formatDayClock(at, now)}` : "";
  return { word: `inactive${since}`, shape: "clock", tone: "quiet" };
}

/** A subagent's state, as the daemon words it; anything else is shown as its own word. */
export function subagentStateLook(state: string): StateLook {
  return SUBAGENT_STATES[state] ?? { word: state, shape: "dashedRing", tone: "quiet" };
}

/** Cost in dollars, to the cent. */
export function costWords(costUsd: number): string {
  return `$${costUsd.toFixed(2)}`;
}

/**
 * In the error of a job that may or may not have been delivered. The daemon words it
 * (sessions daemon/session/errors.py); a test on each side holds the phrase.
 */
const MAYBE_SENT = "It may already have got its first message";

/**
 * The head's error line: `Error: <why>`; a manager's adds that Restart makes a new worktree
 * (ds1 4.2), except for a job in doubt, where Restart only shows that text again.
 */
export function errorWords(node: AgentNode): string {
  if (node.role !== "manager" || node.error?.includes(MAYBE_SENT)) return `Error: ${node.error}`;
  return `Error: ${node.error.replace(/\.+$/, "")}. Restart makes a new worktree.`;
}

/** The tooltip on every `ctx NN%`. */
export const CTX_TITLE = "ctx: how full this agent's context (its working memory) is";
/** The tooltip on Clear. */
export const CLEAR_TITLE =
  "Clear: start this agent on a fresh session from a handoff. It keeps its name and place.";
