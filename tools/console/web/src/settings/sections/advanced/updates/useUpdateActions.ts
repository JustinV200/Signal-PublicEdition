// What the Updates card does: Check now, the update and undo runs (streamed
// into the setup runner's log) and the y / n before an undo. Every finished
// check, update or undo re-reads the status, so a run that ends in a clash
// (exit 3, "needs you") shows the needs Claude state and its Hand to Claude
// button, not just the log.
import { useState } from "react";
import { checkUpdates, runUpdate, UnauthorizedError } from "../../../../api";
import type { UpdateRun } from "../../../../api";
import { useStore } from "../../../../state";
import { useStreamRun } from "../../../../views/setup";
import type { SetupRun } from "../../../../views/setup";

/** The card's actions and what they leave on screen. */
export interface UpdateActions {
  stream: SetupRun<UpdateRun>;
  /** Which run the log shows. */
  lastRun: UpdateRun;
  isChecking: boolean;
  checkError: string | null;
  /** The undo's y / n question is open. */
  isAsking: boolean;
  check: () => Promise<void>;
  start: (run: UpdateRun) => Promise<void>;
  askUndo: () => void;
  answerUndo: (yes: boolean) => void;
}

function failureWords(failure: unknown): string {
  return failure instanceof Error ? failure.message : String(failure);
}

/** The card's actions, bound to the store. */
export function useUpdateActions(): UpdateActions {
  const { dispatch } = useStore();
  const stream = useStreamRun(runUpdate);
  const [lastRun, setLastRun] = useState<UpdateRun>("apply");
  const [isChecking, setIsChecking] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [isAsking, setIsAsking] = useState(false);

  const check = async () => {
    setIsChecking(true);
    setCheckError(null);
    try {
      const next = await checkUpdates();
      dispatch({ type: "updates", updates: next?.availableInEdition ? next : null });
    } catch (failure) {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      setCheckError(failureWords(failure));
    } finally {
      setIsChecking(false);
    }
  };
  const start = async (run: UpdateRun) => {
    setLastRun(run);
    await stream.run(run);
    dispatch({ type: "recheckUpdates" });
  };
  const answerUndo = (yes: boolean) => {
    setIsAsking(false);
    if (yes) void start("undo");
  };

  return {
    stream,
    lastRun,
    isChecking,
    checkError,
    isAsking,
    check,
    start,
    askUndo: () => setIsAsking(true),
    answerUndo,
  };
}
