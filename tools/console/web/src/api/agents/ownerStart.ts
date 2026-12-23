// Starting a manager without the room mark: POST /api/agent/owner-start and .../result (PC only;
// the sessions daemon shows an Allow window). Neither call is ever repeated here. The reply is
// read strictly, so anything odd is "unsure" and never reads as started or as failed.
import { RequestError, request, UnauthorizedError } from "../client";
import { isDict } from "../parseFields";

const STATES = ["asking", "started", "denied", "failed", "unknown"] as const;
const REASONS = ["denied", "no_answer", "no_window"] as const;
/** The statuses that mean this call started nothing (the daemon or the server refused it). */
const REFUSALS = [400, 403, 409];
const ODD_WORDS = "The console sent an answer that made no sense.";

export type StartState = (typeof STATES)[number];
export type DeniedReason = (typeof REASONS)[number];

export interface StartReply {
  request: string;
  state: StartState;
  /** Why it was denied; null when not said, and for every other state. */
  reason: DeniedReason | null;
  /** The new manager's id; set whenever `state` is `started`. */
  agent: string | null;
  error: string;
}

export interface StartBody {
  /** 32 lowercase hex: the daemon starts at most one manager for it. */
  request: string;
  repo: string;
  prompt: string;
  name?: string;
  kind: "code" | "life" | "read";
}

/** refused: this call started nothing, in the daemon's words. unsure: it may or may not have. */
export type StartOutcome =
  | { kind: "reply"; reply: StartReply }
  | { kind: "refused"; words: string }
  | { kind: "unsure"; words: string };

function parseReply(raw: unknown, id: string): StartReply | null {
  if (!isDict(raw) || raw.request !== id) return null;
  const state = STATES.find((known) => known === raw.state);
  const agent = typeof raw.agent === "string" && raw.agent ? raw.agent : null;
  if (!state || (state === "started" && !agent)) return null;
  const reason = state === "denied" ? REASONS.find((known) => known === raw.reason) : undefined;
  const error = typeof raw.error === "string" ? raw.error : "";
  return { request: id, state, reason: reason ?? null, agent, error };
}

/** One POST. @throws {UnauthorizedError} on a 401; every other failure is an outcome. */
async function post(path: string, body: { request: string }): Promise<StartOutcome> {
  try {
    const reply = parseReply(await request(path, body), body.request);
    return reply ? { kind: "reply", reply } : { kind: "unsure", words: ODD_WORDS };
  } catch (error) {
    if (error instanceof UnauthorizedError) throw error;
    const words = error instanceof Error ? error.message : String(error);
    const isRefusal = error instanceof RequestError && REFUSALS.includes(error.status);
    return { kind: isRefusal ? "refused" : "unsure", words };
  }
}

/** Asks for the manager; the Allow window opens on this PC. @throws {UnauthorizedError} */
export function ownerStart(body: StartBody): Promise<StartOutcome> {
  return post("/api/agent/owner-start", body);
}

/** How the start with this request id went. @throws {UnauthorizedError} */
export function ownerStartResult(id: string): Promise<StartOutcome> {
  return post("/api/agent/owner-start/result", { request: id });
}
