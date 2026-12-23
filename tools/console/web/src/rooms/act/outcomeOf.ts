// What a write's result says on its line (spec 19, contract Q29). Pure.
import type { RoomsErrorCode, RoomsResult } from "../../api/rooms";

export interface Outcome {
  kind: "done" | "denied" | "failed";
  /** Whole sentence, lead included. */
  words: string;
  fix: string;
  command: string;
  code: RoomsErrorCode | "";
  /** The write may have gone through: say so, and offer no Retry. */
  isUncertain: boolean;
}

export interface RunOptions {
  /** Before a failure's words: "Vote not sent". "" when the words stand alone. */
  lead: string;
  /** Shown after success; left out, success shows nothing. */
  done?: string;
  /** The line for a write that stopped halfway, from the daemon's `saved` (what changed). */
  partly?(saved: readonly unknown[]): string;
}

const TIMED_OUT = "Nobody answered in 2 minutes. Nothing changed.";
const DENIED = "Not allowed on this PC's desktop. Nothing changed.";
/** For a half-saved write whose caller can't name what changed. */
const PARTLY = "Only part of this was saved.";

const UNCERTAIN = "This may have gone through. Check before you try again.";
/** The answers that don't say whether the daemon did it. */
const UNCERTAIN_CODES: readonly RoomsErrorCode[] = ["daemon_timeout", "daemon_error"];

const plain = (kind: Outcome["kind"], words: string): Outcome => ({
  kind,
  words,
  fix: "",
  command: "",
  code: "",
  isUncertain: false,
});

/** A write that threw: no answer, so nobody knows whether it happened. */
export const thrownOutcome = (): Outcome => ({ ...plain("failed", UNCERTAIN), isUncertain: true });

/** The line for a result; null when there is nothing to say. */
export function outcomeOf(result: RoomsResult, options: RunOptions): Outcome | null {
  // Something went through before the failure, so the server's own words, which may say
  // "nothing was changed" of the part that failed, mustn't stand.
  const saved = result.kind === "done" ? null : result.body.saved;
  const partly =
    Array.isArray(saved) && saved.length > 0 ? (options.partly?.(saved) ?? PARTLY) : null;
  switch (result.kind) {
    case "done":
      return options.done ? plain("done", options.done) : null;
    case "denied":
      return plain("denied", partly ?? (result.timedOut ? TIMED_OUT : DENIED));
    case "refused": {
      const isUncertain = UNCERTAIN_CODES.includes(result.code);
      const led = options.lead ? `${options.lead}: ${result.words}` : result.words;
      return {
        kind: "failed",
        words: partly ?? (isUncertain ? UNCERTAIN : led),
        fix: result.fix,
        command: result.command,
        code: result.code,
        isUncertain,
      };
    }
  }
}
