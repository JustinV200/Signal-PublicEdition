// The one POST every rooms write goes through, and its result (contract 4.4 and part 8).
import { errorMessage, fetchOrExplain, rejectUnauthorized } from "../client";
import { isDict } from "../parseFields";
import type { Dict } from "../parseFields";
import { authHeaders } from "../token";
import { dict, flag, required, text } from "./parse";
import type { RoomsErrorCode, RoomsResult } from "./types";

const ERROR_CODES: readonly RoomsErrorCode[] = [
  "bad_request",
  "no_room",
  "no_invite",
  "refused",
  "changed_meanwhile",
  "conflict",
  "dialog_busy",
  "not_shown",
  "skill_changed",
  "code_wrong",
  "code_closed",
  "unreachable",
  "already_member",
  "needs_recovery_code",
  "bad_recovery_code",
  "not_built",
  "daemon_down",
  "daemon_timeout",
  "daemon_error",
  "busy",
  "not_ready",
  "skill_taken",
  "you_blocked",
];

/** The path of a route on one room. */
export const roomPath = (id: string, rest: string): string =>
  `/api/rooms/${encodeURIComponent(id)}${rest}`;

function refused(body: Dict): RoomsResult<never> {
  return {
    kind: "refused",
    code: ERROR_CODES.find((code) => code === body.code) ?? "refused",
    words: text(body.error),
    fix: text(body.fix),
    command: text(body.command),
    body,
  };
}

/**
 * POSTs one write. `parse` reads what a success adds.
 * @returns done, denied (the desktop dialog), or refused (an HTTP error with `{error}`).
 * @throws UnauthorizedError on a 401; Error when the server doesn't answer or sends no JSON.
 */
export async function postRoomsPath<T extends object>(
  path: string,
  body: object,
  parse: (reply: Dict) => T,
): Promise<RoomsResult<T>> {
  const response = await fetchOrExplain(path, {
    method: "POST",
    credentials: "same-origin",
    headers: { ...authHeaders(), "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  rejectUnauthorized(response);
  const fallback = response.clone(); // json() consumes the body
  const reply: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    if (isDict(reply) && text(reply.error)) return refused(reply);
    throw new Error(await errorMessage(path, fallback));
  }
  if (flag(dict(reply).denied)) {
    const denied = dict(reply);
    const words = text(denied.words);
    return { kind: "denied", timedOut: flag(denied.timedOut), words, body: denied };
  }
  // Only a real `ok: true` counts as done.
  const done = required(reply, (row) => (row.ok === true ? row : null));
  return { kind: "done", ...parse(done) };
}

/** What a write that adds nothing parses. */
export const nothing = (): object => ({});

/** POST /api/rooms/{room}/{verb}. */
export function postRoom<T extends object = object>(
  id: string,
  verb: string,
  body: object,
  parse: (reply: Dict) => T = nothing as () => T,
): Promise<RoomsResult<T>> {
  return postRoomsPath(roomPath(id, `/${verb}`), body, parse);
}

/** POST /api/rooms/{verb} (no room). */
export function postRooms<T extends object = object>(
  verb: string,
  body: object,
  parse: (reply: Dict) => T = nothing as () => T,
): Promise<RoomsResult<T>> {
  return postRoomsPath(`/api/rooms/${verb}`, body, parse);
}
