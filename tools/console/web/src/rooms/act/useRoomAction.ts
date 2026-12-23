// Every rooms write goes through here: one at a time, never throwing, and its result on a
// line (ActionLine) that takes focus when the run lost it.
import { useCallback, useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { UnauthorizedError } from "../../api/client";
import type { RoomsResult } from "../../api/rooms";
import { useStore } from "../../state";
import { isFocusLost } from "../../ui";
import { outcomeOf, thrownOutcome } from "./outcomeOf";
import type { Outcome, RunOptions } from "./outcomeOf";

export interface RoomAction {
  isPending: boolean;
  outcome: Outcome | null;
  /** Resolves to the result when done, else null. Never throws. Ignored while pending. */
  run<T extends object>(
    call: () => Promise<RoomsResult<T>>,
    options: RunOptions,
  ): Promise<({ kind: "done" } & T) | null>;
  clear(): void;
  /** Put on the ActionLine: focus goes there after a run that lost it. */
  lineRef: RefObject<HTMLParagraphElement | null>;
}

/** One write button group's state: `run` it, show it with `ActionLine`. */
export function useRoomAction(): RoomAction {
  const [isPending, setIsPending] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  // Refs, so a second click in the same tick is ignored and a late reply sets nothing.
  const isRunning = useRef(false);
  const isMounted = useRef(true);
  const hasRun = useRef(false);
  const lineRef = useRef<HTMLParagraphElement>(null);
  const { dispatch } = useStore();

  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);

  // After the line has rendered.
  useEffect(() => {
    if (isPending || !hasRun.current) return;
    hasRun.current = false;
    if (isFocusLost()) lineRef.current?.focus();
  }, [isPending]);

  const run = useCallback(
    async <T extends object>(call: () => Promise<RoomsResult<T>>, options: RunOptions) => {
      if (isRunning.current) return null;
      isRunning.current = true;
      setIsPending(true);
      setOutcome(null);
      let done: ({ kind: "done" } & T) | null = null;
      let next: Outcome | null = null;
      try {
        const result = await call();
        if (result.kind === "done") done = result;
        next = outcomeOf(result, options);
      } catch (error) {
        if (error instanceof UnauthorizedError) {
          dispatch({ type: "auth", auth: "out" });
        } else {
          next = thrownOutcome();
        }
      }
      isRunning.current = false;
      if (isMounted.current) {
        hasRun.current = true;
        setOutcome(next);
        setIsPending(false);
      }
      return done;
    },
    [dispatch],
  );

  const clear = useCallback(() => setOutcome(null), []);
  return { isPending, outcome, run, clear, lineRef };
}
