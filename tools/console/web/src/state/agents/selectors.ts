// Reads on the agents slice shared by the desktop and phone pages: which
// agent is targeted, which fix its state calls for (Start main, Restart),
// and which chat rows and live streams belong to it.
import type { AgentNode, AgentTree } from "../../api";
import type { LocalMessage } from "../types";
import type { AgentsState, LiveStream } from "./types";

/** What an agent's state calls for: `start` (main isn't running), `restart` (error), or none. */
export type AgentFix = "start" | "restart" | null;

/** The agent with this id in the tree; null when it isn't there (or there is no tree yet). */
export function findAgent(tree: AgentTree | null, id: string | null): AgentNode | null {
  if (!tree || id === null) return null;
  if (tree.main?.id === id) return tree.main;
  return tree.managers.find((node) => node.id === id) ?? null;
}

/** How many messages from agents the owner hasn't seen: main's and every manager's `unread`, summed. */
export function treeUnreadTotal(tree: AgentTree | null): number {
  if (!tree) return 0;
  return [...(tree.main ? [tree.main] : []), ...tree.managers].reduce(
    (sum, node) => sum + node.unread,
    0,
  );
}

/** The agent the composer sends to: the targeted one, else main (null before a tree or main). */
export function targetAgent(agents: AgentsState): AgentNode | null {
  return findAgent(agents.tree, agents.target) ?? agents.tree?.main ?? null;
}

/** An agent's name in the chat: `Main` for main (or before there is one), else its own. */
export function agentLabel(node: AgentNode | null): string {
  return !node || node.role === "main" ? "Main" : node.name;
}

/**
 * The name an approval card gives its asker: its label from the tree; `An agent` before the
 * tree arrives (its id would mean nothing); its id when the tree doesn't have it.
 */
export function askerName(tree: AgentTree | null, agentId: string): string {
  const node = findAgent(tree, agentId || null);
  if (node) return agentLabel(node);
  return tree === null || !agentId ? "An agent" : agentId;
}

/**
 * The fix for an agent. Main gets Start whenever it isn't running: missing, stopped, or
 * no longer live (the keeper gave up); `start-main` also restarts a main in error. A
 * manager in `error` gets Restart, unless its next turn already waits (throttled mode).
 *
 * @param node The agent; null means main is missing.
 * @param isMain Whether it is (or stands for) main.
 */
export function agentFix(node: AgentNode | null, isMain: boolean): AgentFix {
  if (isMain && (!node || node.state === "stopped" || !node.isLive)) return "start";
  if (node?.state === "error" && !node.waitsTurn) return isMain ? "start" : "restart";
  return null;
}

/**
 * Whether a chat row belongs to the agent shown: a row names its agent, and a row with
 * none (the owner's sends to main, console notes, an older server's replies) is main's.
 *
 * @param mainId Main's id from the tree; null before it.
 * @param shownId The agent shown; null is main.
 */
export function isRowFor(
  row: LocalMessage,
  mainId: string | null,
  shownId: string | null,
): boolean {
  const rowAgent = row.agent ?? null;
  const isMainRow = rowAgent === null || rowAgent === mainId;
  return shownId === null || shownId === mainId ? isMainRow : rowAgent === shownId;
}

/** The agent's parts still being written, oldest first. */
export function streamsFor(agents: AgentsState, agentId: string | null): LiveStream[] {
  const id = agentId ?? agents.tree?.main?.id ?? null;
  return Object.values(agents.streams)
    .filter((stream) => stream.agent === id)
    .sort((a, b) => a.startedAt - b.startedAt);
}

/**
 * What the chat log's tail (after its rows) looks like, as a key for `useFollow`'s
 * `tailKey`: the shown agent's streamed text length and the waiting approvals. It
 * changes on every delta, so a growing reply keeps the end pinned.
 */
export function chatTailKey(agents: AgentsState): string {
  const streamed = streamsFor(agents, agents.target).reduce((sum, s) => sum + s.text.length, 0);
  return `${streamed}|${agents.approvals.length}`;
}
