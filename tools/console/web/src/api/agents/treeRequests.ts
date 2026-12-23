// The routes behind Home's agent tree: what a close would cancel, closing managers, pins, the
// model menu, and the two marks a viewed agent leaves (opened: sorts it up; read: clears its unread count).
// Close and pin are desktop-only on the server; opened and read are on both doors. What changed
// comes back on the event stream (the tree), so these replies are only checked, not stored.
import { request } from "../client";
import { dictList, isDict, numberOrNull, stringOr } from "../parseFields";
import { parseModelMenu } from "./parse";
import type { ModelMenu } from "./types";

/** What closing one manager would cancel or leave behind (GET /api/agent/remove-check). */
export interface CloseCheck {
  name: string;
  pinned: boolean;
  /** Subagents still working; they stop with their manager. */
  subagentsRunning: number;
  /** Open waits; a close cancels them. */
  waits: number;
  hasWorktree: boolean;
  /** Uncommitted files in its worktree; null when there is none or the check failed. */
  uncommitted: boolean | null;
  /** Commits on its branch not yet on `target`; null when unknown. */
  unlandedCommits: number | null;
  branch: string | null;
  target: string | null;
}

/** POST /api/agent/remove's answer: who went, and who was kept with the reason in words. */
export interface CloseResult {
  removed: string[];
  skipped: { agent: string; reason: string }[];
}

const count = (value: unknown): number => numberOrNull(value) ?? 0;

/** GET /api/agent/remove-check. Throws on a failed call or a reply that isn't an object. */
export async function getCloseCheck(agent: string): Promise<CloseCheck> {
  const reply = await request(`/api/agent/remove-check?agent=${encodeURIComponent(agent)}`);
  if (!isDict(reply)) throw new Error("the close check reply was empty");
  return {
    name: stringOr(reply.name, ""),
    pinned: reply.pinned === true,
    subagentsRunning: count(reply.subagentsRunning),
    waits: count(reply.waits),
    hasWorktree: reply.hasWorktree === true,
    uncommitted: typeof reply.uncommitted === "boolean" ? reply.uncommitted : null,
    unlandedCommits: numberOrNull(reply.unlandedCommits),
    branch: stringOr(reply.branch, null),
    target: stringOr(reply.target, null),
  };
}

/**
 * POST /api/agent/remove: stops these managers and takes them off the tree (their worktree and
 * branch stay). With `onlyInactive` the server skips any that became active or pinned since.
 */
export async function closeAgents(agents: string[], onlyInactive: boolean): Promise<CloseResult> {
  const reply = await request("/api/agent/remove", { agents, onlyInactive });
  const body = isDict(reply) ? reply : {};
  return {
    removed: Array.isArray(body.removed)
      ? body.removed.filter((id): id is string => typeof id === "string")
      : [],
    skipped: dictList(body.skipped).map((row) => ({
      agent: stringOr(row.agent, ""),
      reason: stringOr(row.reason, "it was kept"),
    })),
  };
}

/** POST /api/agent/pin. Resolves with whether the agent is pinned now. */
export async function setPinned(agent: string, pinned: boolean): Promise<boolean> {
  const reply = await request("/api/agent/pin", { agent, pinned });
  return isDict(reply) && typeof reply.pinned === "boolean" ? reply.pinned : pinned;
}

/** POST /api/agent/opened: the owner opened this agent's view (it sorts up the tree). */
export async function noteOpened(agent: string): Promise<void> {
  await request("/api/agent/opened", { agent });
}

/** POST /api/agent/read: marks one agent's new messages seen, or every agent's with null. */
export async function markRead(agent: string | null): Promise<void> {
  await request("/api/agent/read", agent === null ? {} : { agent });
}

/** GET /api/agent/models: what the agent could switch to. Throws with the server's words. */
export async function getModelMenu(agent: string): Promise<ModelMenu> {
  return parseModelMenu(await request(`/api/agent/models?agent=${encodeURIComponent(agent)}`));
}

/** POST /api/agent/model: switches the running agent's model. Throws with the plain reason. */
export async function switchModel(agent: string, model: string): Promise<void> {
  await request("/api/agent/model", { agent, model });
}

/** POST /api/agent/subagent-model: asks `agent` to move a subagent; `now` stops its turn. */
export async function askSubagentModel(
  agent: string,
  subagent: string,
  model: string,
  when: "now" | "next",
): Promise<void> {
  await request("/api/agent/subagent-model", { agent, subagent, model, when });
}
