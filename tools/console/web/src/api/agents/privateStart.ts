// Starting a private job: POST /api/agent/private-start (PC only). The daemon makes at most one
// job per request id, so sending the same request again is always safe.
import { RequestError, request, UnauthorizedError } from "../client";
import { isDict } from "../parseFields";

/** The statuses that mean this call started nothing. */
const REFUSALS = [400, 403, 409];
const ODD_WORDS = "The console sent an answer that made no sense.";

export interface PrivateStartBody {
  request: string;
  repo: string;
  prompt: string;
  name?: string;
  /** `local/<id>`. */
  model: string;
  /** The outside tools ticked: shell, web, mail. */
  allow: string[];
}

export type PrivateStartOutcome =
  { kind: "started"; agent: string } | { kind: "refused"; words: string } | { kind: "unsure" };

/** One POST. @throws {UnauthorizedError} on a 401; every other failure is an outcome. */
export async function privateStart(body: PrivateStartBody): Promise<PrivateStartOutcome> {
  try {
    const reply = await request("/api/agent/private-start", body);
    const agent = isDict(reply) && typeof reply.agent === "string" ? reply.agent : "";
    if (agent) return { kind: "started", agent };
    return { kind: "refused", words: ODD_WORDS };
  } catch (error) {
    if (error instanceof UnauthorizedError) throw error;
    const isRefusal = error instanceof RequestError && REFUSALS.includes(error.status);
    return isRefusal ? { kind: "refused", words: error.message } : { kind: "unsure" };
  }
}
