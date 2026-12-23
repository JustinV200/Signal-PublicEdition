// Starts a job run from the page (POST /api/tools/jobhunt/run): shared by the run line's `Run now`
// and the questions' `Retry now`. The server answers once the run's log appears, so `isStarting`
// holds until then. A failure is worded, never thrown; the page's list refreshes either way.
import { useState } from "react";
import { partError, postToolAction } from "../../../api";
import type { ListState } from "../../frame";

const RUN_PATH = "/api/tools/jobhunt/run";

/** `couldn't start: <why>`, without saying it twice when the server's words already do. */
export function failureWords(prefix: string, error: unknown): string {
  const why = partError(error instanceof Error ? error.message : String(error)).error;
  return why.startsWith("couldn't") ? why : `${prefix}: ${why}`;
}

export interface RunNow {
  isStarting: boolean;
  /** Words for the last failed start; null when none. */
  failure: string | null;
  start: () => Promise<void>;
}

/** The start action and its state; `state.refresh` runs after every try. */
export function useRunNow(state: ListState): RunNow {
  const [isStarting, setIsStarting] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  const start = async () => {
    setIsStarting(true);
    setFailure(null);
    try {
      await postToolAction(RUN_PATH, {});
    } catch (error) {
      setFailure(failureWords("couldn't start", error));
    }
    state.refresh();
    setIsStarting(false);
  };

  return { isStarting, failure, start };
}
