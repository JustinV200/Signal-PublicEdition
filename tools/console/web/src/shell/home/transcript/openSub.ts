// Which subagent's transcript Home has open, and what the tree says about it now.
import type { AgentNode, AgentTree, SubagentNode } from "../../../api";
import { findAgent } from "../../../state";

/** The open transcript: the manager's id and the subagent's id (the tree's). */
export interface OpenSub {
  agentId: string;
  subId: string;
}

/** The open subagent and its manager as the tree has them; null when either has left it. */
export function resolveOpenSub(
  tree: AgentTree | null,
  open: OpenSub,
): { manager: AgentNode; sub: SubagentNode } | null {
  const manager = findAgent(tree, open.agentId);
  const sub = manager?.subagents.find((candidate) => candidate.id === open.subId);
  return manager && sub ? { manager, sub } : null;
}
