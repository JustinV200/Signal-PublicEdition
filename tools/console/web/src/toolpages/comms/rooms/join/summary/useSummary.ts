// Reads the summary on open, after a drop and on reload, never on events; again every 3 s while
// the room's log hasn't arrived.
import { useCallback, useEffect, useReducer, useState } from "react";
import { UnauthorizedError } from "../../../../../api/client";
import { getSummary } from "../../../../../api/rooms";
import { readErrorOf } from "../../../../../rooms";
import type { ReadError } from "../../../../../rooms";
import { useStore } from "../../../../../state";
import { usePageVisible } from "../../../../../ui";
import type { EmailDraft } from "../../shared";
import { createRounds } from "./rounds";
import { initialSummaryState, summaryState } from "./summaryState";
import type { SummaryForm, SummaryState } from "./summaryState";

const WAIT_MS = 3000;

/** A summary with no hash can't be confirmed, and its fields may be stand-ins: show none. */
const UNUSABLE: ReadError = {
  error: "couldn't check what joining this room allows",
  fix: "",
  command: "",
  code: "",
};

export function useSummary(
  room: string,
  purpose: "join" | "opt_in",
  email: EmailDraft,
): {
  state: SummaryState;
  error: ReadError | null;
  onForm(form: SummaryForm): void;
  drop(): void;
  reload(): void;
} {
  const [state, send] = useReducer(summaryState, email, initialSummaryState);
  const [error, setError] = useState<ReadError | null>(null);
  const [isArriving, setIsArriving] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [rounds] = useState(createRounds);
  const isVisible = usePageVisible();
  const { dispatch } = useStore();

  const read = useCallback(() => {
    const ticket = rounds.start();
    getSummary(room, purpose).then(
      (reply) => {
        if (!rounds.take(ticket)) return;
        setIsArriving(!reply.ready);
        const isUnusable = reply.ready && !reply.summary.hash;
        setError(isUnusable ? UNUSABLE : null);
        if (reply.ready && !isUnusable) {
          send({ type: "read", summary: reply.summary, now: performance.now() });
        }
      },
      (failure: unknown) => {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        else if (rounds.take(ticket)) setError(readErrorOf(failure));
      },
    );
  }, [room, purpose, rounds, dispatch]);

  useEffect(read, [read, attempt]);

  useEffect(() => {
    if (!isArriving || !isVisible) return;
    const timer = setInterval(read, WAIT_MS);
    return () => clearInterval(timer);
  }, [isArriving, isVisible, read]);

  const reload = () => {
    rounds.next();
    setError(null);
    setAttempt((count) => count + 1);
  };

  return {
    state,
    error,
    onForm: (form) => send({ type: "form", form }),
    drop: () => {
      send({ type: "drop" });
      reload();
    },
    reload,
  };
}
