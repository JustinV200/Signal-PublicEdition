// A failed read as the words a screen shows: the server's error, its fix, command and code.
import { RequestError } from "../../api/client";
import type { PartError } from "../../api";

export interface ReadError extends PartError {
  /** "" when the server gave none. */
  code: string;
}

const textOf = (value: unknown) => (typeof value === "string" ? value : "");

/** What a thrown read says. */
export function readErrorOf(error: unknown): ReadError {
  const body = error instanceof RequestError ? error.body : null;
  const message = error instanceof Error ? error.message : String(error);
  // AbortSignal.timeout's own words are the browser's, not ours.
  const isTimeout = error instanceof Error && error.name === "TimeoutError";
  return {
    error: isTimeout ? "the console took too long to answer" : message,
    fix: textOf(body?.fix),
    command: textOf(body?.command),
    code: textOf(body?.code),
  };
}
