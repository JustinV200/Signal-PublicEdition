// One agent control's request (Start, Restart, Clear, Allow, Deny): whether
// it is in flight, and why it failed, in the server's words. What it changed
// comes back on the event stream, so a success needs nothing more here.
import { useCallback, useState } from "react";
import { UnauthorizedError } from "../api";
import { useStore } from "../state";

export interface AgentCall {
  /** Runs `request` unless one is already in flight. */
  run: (request: () => Promise<unknown>) => void;
  isPending: boolean;
  /** The last failure's words; null after a success or before any run. */
  error: string | null;
}

/** A control's request state; a 401 signs the page out, as every other request does. */
export function useAgentCall(): AgentCall {
  const { dispatch } = useStore();
  const [isPending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(
    (request: () => Promise<unknown>) => {
      if (isPending) return;
      setPending(true);
      setError(null);
      request()
        .catch((failure: unknown) => {
          if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
          setError(failure instanceof Error ? failure.message : String(failure));
        })
        .finally(() => setPending(false));
    },
    [isPending, dispatch],
  );
  return { run, isPending, error };
}
