// The named managers routes. Each call throws with the server's plain words when refused.
import { request } from "../client";
import { isDict } from "../parseFields";
import { parseManager, parseNamedManagers } from "./parse";
import type { NamedManager, NamedManagerDraft, NamedManagerList } from "./types";

const PATH = "/api/named-managers";

/** GET /api/named-managers. */
export async function getNamedManagers(): Promise<NamedManagerList> {
  return parseNamedManagers(await request(PATH));
}

/**
 * POST /api/named-managers: adds the manager, or replaces the one with its `id`. Resolves with
 * it as stored, or null when it was saved but the reply made no sense: that is no refusal.
 */
export async function saveNamedManager(draft: NamedManagerDraft): Promise<NamedManager | null> {
  const reply = await request(PATH, draft);
  try {
    return parseManager(isDict(reply) ? reply.manager : null);
  } catch {
    return null;
  }
}

/** POST /api/named-managers/delete: removes the setup; its agent, if any, stays. */
export async function deleteNamedManager(id: string): Promise<void> {
  await request(`${PATH}/delete`, { id });
}

/** POST /api/named-managers/open: finds or makes its agent. Resolves with the agent's id. */
export async function openNamedManager(name: string): Promise<string> {
  const reply = await request(`${PATH}/open`, { name });
  if (!isDict(reply) || typeof reply.agent !== "string" || !reply.agent)
    throw new Error("the server didn't say which agent it is");
  return reply.agent;
}

/**
 * POST /api/named-managers/restore, for a damaged file. Resolves true when the last good copy
 * came back, false when there was none and the list starts empty.
 */
export async function restoreNamedManagers(): Promise<boolean> {
  const reply = await request(`${PATH}/restore`, {});
  return isDict(reply) && reply.restored === true;
}
