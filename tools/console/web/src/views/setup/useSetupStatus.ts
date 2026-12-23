// The tools' health for Settings > Tools and the wizard's summary: GET /api/setup/status,
// the console's held status (no process runs for a read). It reads on mount, on reload()
// and on the Refresh tick; Check again POSTs the refresh, and while a re-read is running
// it re-reads every REFRESHING_POLL_MS (still just the held copy) until it ends.
import { useCallback, useEffect, useState } from "react";
import { getSetupStatus, refreshSetupStatus, UnauthorizedError } from "../../api";
import type { SetupStatus, ToolHealth } from "../../api";
import { useStore } from "../../state";
import type { SetupQuery } from "./useSetupQuery";

/** How often the held status is re-read while a re-read is running. */
const REFRESHING_POLL_MS = 2000;

export type SetupStatusQuery = SetupQuery<ToolHealth[]> & {
  /** When the rows were read (ISO); null before the first answer. */
  checkedAt: string | null;
  refreshing: boolean;
  /** Re-reads every tool now (Check again). */
  checkAgain: () => void;
};

/** The held setup status, with Check again. */
export function useSetupStatus(): SetupStatusQuery {
  const { state, dispatch } = useStore();
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const refreshing = status?.refreshing === true;

  const take = useCallback(
    (read: Promise<SetupStatus>, isCurrent: () => boolean) =>
      read
        .then((answer) => {
          if (!isCurrent()) return;
          setStatus(answer);
          setError(answer.error);
        })
        .catch((failure: unknown) => {
          if (!isCurrent()) return;
          if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
          setError(failure instanceof Error ? failure.message : String(failure));
        })
        .finally(() => {
          if (isCurrent()) setIsLoading(false);
        }),
    [dispatch],
  );

  useEffect(() => {
    let isCurrent = true;
    void take(getSetupStatus(), () => isCurrent);
    return () => {
      isCurrent = false;
    };
  }, [tick, state.refreshTick, take]);

  // A running re-read: look at the held copy until it says it is done.
  useEffect(() => {
    if (!refreshing) return;
    const timer = setTimeout(() => setTick((old) => old + 1), REFRESHING_POLL_MS);
    return () => clearTimeout(timer);
  }, [refreshing, status]);

  const reload = useCallback(() => setTick((old) => old + 1), []);
  const checkAgain = useCallback(() => {
    setIsLoading(true);
    void take(refreshSetupStatus(), () => true);
  }, [take]);

  return {
    data: status?.rows ?? null,
    error,
    loading: isLoading,
    reload,
    checkedAt: status?.checkedAt ?? null,
    refreshing,
    checkAgain,
  };
}
