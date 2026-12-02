// What the Updates card does: Check now, the update and undo runs (streamed
// into the setup runner's log), the y / n before an undo, the hand-off to
// Claude, and the `updateIntent` a Commands entry leaves in the store, which
// is taken once on mounting. Every finished check, update or undo re-reads the
// status, so a run that ends in a clash (exit 3, "needs you") shows the needs
// Claude state and its Hand to Claude button, not just the log.
import { useEffect, useState } from "react";
import { checkUpdates, getUpdatePrompt, runUpdate, UnauthorizedError } from "../../../api";
import type { UpdateRun } from "../../../api";
import { useStore } from "../../../state";
import { useHandOff, useStreamRun } from "../../setup";
import type { SetupRun } from "../../setup";

/** The card's actions and what they leave on screen. */
export interface UpdateActions {
  stream: SetupRun<UpdateRun>;
  /** Which run the log shows. */
  lastRun: UpdateRun;
  isChecking: boolean;
  checkError: string | null;
  /** The undo's y / n question is open. */
  isAsking: boolean;
  /** The result of a hand-off started from Commands, in words. */
  handOffNote: string | null;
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
  const { state, dispatch } = useStore();
  const { handOff } = useHandOff();
  const { updates, updateIntent } = state;
  const stream = useStreamRun(runUpdate);
  const [lastRun, setLastRun] = useState<UpdateRun>("apply");
  const [isChecking, setIsChecking] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [isAsking, setIsAsking] = useState(false);
  const [handOffNote, setHandOffNote] = useState<string | null>(null);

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
  // The `update signal` command while Claude is needed: hand over now, like the button.
  const handOffNow = async () => {
    try {
      setHandOffNote(await handOff(await getUpdatePrompt()));
    } catch (failure) {
      setHandOffNote(`Couldn't hand to Claude: ${failureWords(failure)}`);
    }
  };
  const answerUndo = (yes: boolean) => {
    setIsAsking(false);
    if (yes) void start("undo");
  };

  // A Commands entry's request, taken once. The effect only starts what a click would
  // (it syncs the card with a request made outside it), so its setStates are the click's.
  /* eslint-disable react-hooks/set-state-in-effect */
  useEffect(() => {
    if (!updateIntent || !updates) return;
    dispatch({ type: "updateIntent", intent: null });
    if (updateIntent === "check") void check();
    else if (updateIntent === "update" && updates.state === "available") void start("apply");
    else if (updateIntent === "update" && updates.state === "needs_claude") void handOffNow();
    else if (updateIntent === "undo" && updates.canUndo) setIsAsking(true);
    // The actions close over fresh state each render; only a new intent should run them.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [updateIntent, updates === null]);
  /* eslint-enable react-hooks/set-state-in-effect */

  return {
    stream,
    lastRun,
    isChecking,
    checkError,
    isAsking,
    handOffNote,
    check,
    start,
    askUndo: () => setIsAsking(true),
    answerUndo,
  };
}
