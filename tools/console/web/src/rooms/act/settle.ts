// One write's result as what a box does with it: empty, keep the draft, or offer Retry.
// Retry is offered only when the write surely didn't happen. The desktop's room boxes and the
// phone's use it. Part of rooms/act.
import { UnauthorizedError } from "../../api/client";
import type { RoomsResult } from "../../api/rooms";
import { outcomeOf, thrownOutcome } from "./outcomeOf";

/** Longer than any server limit for these routes. */
export const SEND_LIMIT_MS = 45_000;
/** What an unanswered write says. */
export const UNSURE_WORDS = thrownOutcome().words;

/** The daemon's cap on one message, in UTF-8 bytes. */
const MAX_BYTES = 16 * 1024;
const KB = 1024;

/** What a box says instead of sending a message over the daemon's limit; null when it fits. */
export function tooLongWords(message: string): string | null {
  const bytes = new TextEncoder().encode(message).length;
  if (bytes <= MAX_BYTES) return null;
  const size = Math.ceil(bytes / KB);
  return `This is too long to send (${size} KB; the limit is ${MAX_BYTES / KB} KB). Nothing was sent.`;
}

/** Rejects after `SEND_LIMIT_MS`; the request may still land. Always clears its timer. */
export function withLimit<T>(work: Promise<T>): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const limit = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error(UNSURE_WORDS)), SEND_LIMIT_MS);
  });
  return Promise.race([work, limit]).finally(() => clearTimeout(timer));
}

/**
 * Runs one write under the limit.
 * @returns sent, or kept with words (no answer, unsure, or denied on the desktop).
 * @throws Error with the daemon's words on a definite refusal, so the box shows Retry;
 * UnauthorizedError on a 401.
 */
export async function settle(
  call: () => Promise<RoomsResult<object>>,
): Promise<{ kind: "sent" } | { kind: "kept"; words: string }> {
  let result: RoomsResult<object>;
  try {
    result = await withLimit(call());
  } catch (failure) {
    if (failure instanceof UnauthorizedError) throw failure;
    return { kind: "kept", words: UNSURE_WORDS };
  }
  const outcome = outcomeOf(result, { lead: "" });
  if (!outcome) return { kind: "sent" };
  if (outcome.isUncertain || outcome.kind === "denied") {
    return { kind: "kept", words: outcome.words };
  }
  throw new Error(outcome.words);
}
