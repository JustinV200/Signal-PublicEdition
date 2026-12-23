// The public edition's update button: GET /api/updates (the last check),
// POST /api/updates/check (check now), GET /api/updates/prompt (the Hand to
// Claude message) and the two streamed runs, POST /api/updates/apply and
// /undo, read through the setup runner's NDJSON client. A 404 on /api/updates
// means a copy without the update route: the reader answers null and the page shows no
// update surface at all.
import { errorMessage, fetchOrExplain, rejectUnauthorized } from "../client";
import { isDict, numberOrNull, stringOr } from "../parseFields";
import { streamNdjson } from "../setup";
import type { SetupResult } from "../setup";
import { authHeaders } from "../token";

const UPDATES_PATH = "/api/updates";
const HTTP_NOT_FOUND = 404;

export type UpdateStateName =
  "up_to_date" | "available" | "needs_claude" | "blocked" | "error" | "unknown";

const STATES: readonly UpdateStateName[] = [
  "up_to_date",
  "available",
  "needs_claude",
  "blocked",
  "error",
  "unknown",
];

/** What GET /api/updates answers. */
export interface UpdatesPayload {
  availableInEdition: boolean;
  state: UpdateStateName;
  behind: number;
  ahead: number;
  /** The working tree has uncommitted edits (the update commits them first). */
  dirty: boolean;
  /** Paths that clash with the new version (state `needs_claude`). */
  conflicts: string[];
  /** When the last check ran (ISO time); null before one. */
  checkedAt: string | null;
  message: string;
  running: boolean;
  canUndo: boolean;
  lastResult: string | null;
}

/** Which streamed run to start. */
export type UpdateRun = "apply" | "undo";

/** A reply as the page's payload; throws on a body that isn't one. */
export function parseUpdates(raw: unknown): UpdatesPayload {
  if (!isDict(raw)) throw new Error("/api/updates: unexpected reply");
  const state = STATES.find((name) => name === raw.state) ?? "unknown";
  return {
    availableInEdition: raw.available_in_edition === true,
    state,
    behind: numberOrNull(raw.behind) ?? 0,
    ahead: numberOrNull(raw.ahead) ?? 0,
    dirty: raw.dirty === true,
    conflicts: Array.isArray(raw.conflicts)
      ? raw.conflicts.filter((path): path is string => typeof path === "string")
      : [],
    checkedAt: stringOr(raw.checked_at, null),
    message: stringOr(raw.message, ""),
    running: raw.running === true,
    canUndo: raw.can_undo === true,
    lastResult: stringOr(raw.last_result, null),
  };
}

async function call(path: string, method: "GET" | "POST"): Promise<Response> {
  const response = await fetchOrExplain(path, {
    method,
    credentials: "same-origin",
    headers: authHeaders(),
  });
  rejectUnauthorized(response);
  return response;
}

async function readPayload(path: string, method: "GET" | "POST"): Promise<UpdatesPayload | null> {
  const response = await call(path, method);
  if (response.status === HTTP_NOT_FOUND) return null;
  if (!response.ok) throw new Error(await errorMessage(path, response));
  return parseUpdates(await response.json());
}

/** GET /api/updates; null on a 404 (a copy without the update route). */
export function getUpdates(): Promise<UpdatesPayload | null> {
  return readPayload(UPDATES_PATH, "GET");
}

/** POST /api/updates/check: fetches now and answers the new status; null on a 404. */
export function checkUpdates(): Promise<UpdatesPayload | null> {
  return readPayload(`${UPDATES_PATH}/check`, "POST");
}

/** GET /api/updates/prompt: the message that hands the update to Claude. */
export async function getUpdatePrompt(): Promise<string> {
  const path = `${UPDATES_PATH}/prompt`;
  const response = await call(path, "GET");
  if (!response.ok) throw new Error(await errorMessage(path, response));
  const body: unknown = await response.json();
  const prompt = isDict(body) ? stringOr(body.prompt, "") : "";
  if (!prompt) throw new Error(`${path}: unexpected reply`);
  return prompt;
}

/**
 * Runs the update or its undo, streamed like a setup command. A 409 (already
 * running, or nothing to do) rejects with a SetupBusyError carrying the reason.
 */
export function runUpdate(run: UpdateRun, onLine?: (line: string) => void): Promise<SetupResult> {
  return streamNdjson(`${UPDATES_PATH}/${run}`, {}, onLine);
}
