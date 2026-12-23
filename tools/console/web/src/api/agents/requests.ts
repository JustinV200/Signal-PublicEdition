// The agent routes (spec 7.1-7.4) and the saved look (plan D14). Each is one
// POST or GET through api's shared JSON request, so a 401 signs the page out
// the same way as every other call. What changed comes back on the event
// stream (the tree, the reply, the resolved approval), not in these replies.
import { request } from "../client";
import { parseIdReply } from "../parse";
import { parseAppearance, parseThrottledMode } from "./parse";
import type { Appearance, SendMode, ThrottledChange, ThrottledMode } from "./types";

export const APPEARANCE_PATH = "/api/settings/appearance";

/** What a chat send carries: the text, its agent (null for main) and the mode. */
export interface AgentSend {
  text: string;
  agent: string | null;
  mode: SendMode;
}

/** POST /api/agent/send. Resolves with the server's id for the message's row. */
export async function sendToAgent(send: AgentSend): Promise<{ id: string }> {
  const body = send.agent === null ? { text: send.text, mode: send.mode } : send;
  return parseIdReply(await request("/api/agent/send", body));
}

/** POST /api/agent/clear: a fresh session from a handoff; the agent keeps its id and place. */
export async function clearAgent(agent: string): Promise<void> {
  await request("/api/agent/clear", { agent });
}

/** POST /api/agent/restart: starts an agent in `error` again under the same id. */
export async function restartAgent(agent: string): Promise<void> {
  await request("/api/agent/restart", { agent });
}

/** POST /api/agent/start-main: starts main whenever it isn't running (d07's `ensure_main`). */
export async function startMain(): Promise<void> {
  await request("/api/agent/start-main", {});
}

/** POST /api/approve. Resolves false when the call had already ended (a stale card). */
export async function answerApproval(id: string, allow: boolean): Promise<boolean> {
  const reply = await request("/api/approve", { id, allow });
  return (
    typeof reply === "object" && reply !== null && "answered" in reply && reply.answered === true
  );
}

/** GET /api/settings/appearance: the saved theme and High contrast. Throws when unavailable. */
export async function getAppearance(): Promise<Appearance> {
  return parseAppearance(await request(APPEARANCE_PATH));
}

/**
 * POST /api/settings/appearance: saves the theme and High contrast (both pages allow it).
 *
 * @param look The new look.
 * @returns What the server saved. Throws on a refusal (an unknown theme) or a failed call.
 */
export async function saveAppearance(look: Appearance): Promise<Appearance> {
  return parseAppearance(await request(APPEARANCE_PATH, look));
}

/**
 * POST /api/full-auto: full auto for every agent (the PC's Settings and the phone's Home).
 *
 * @param on Turn it on or off.
 * @returns Whether it's on now. Every page also hears it as a `full_auto` event.
 */
export async function setFullAuto(on: boolean): Promise<boolean> {
  const reply = await request("/api/full-auto", { on });
  return typeof reply === "object" && reply !== null && "on" in reply && reply.on === true;
}

/**
 * POST /api/throttled-mode: fewer agents at once (Home and the phone's Home).
 *
 * @param change The switch, the number of agents or both.
 * @returns What holds now. Every page also hears it as a `throttled_mode` event.
 */
export async function setThrottledMode(change: ThrottledChange): Promise<ThrottledMode> {
  const mode = parseThrottledMode(await request("/api/throttled-mode", change));
  if (mode === null) throw new Error("the server sent no throttled mode");
  return mode;
}
