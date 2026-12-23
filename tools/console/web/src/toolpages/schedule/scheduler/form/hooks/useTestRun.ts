// Test run now (ds7 3.7): queue one run of the unsaved item, then ask the history for that run
// every 2 s, up to 60 s, until the daemon has taken it in. Nothing is saved. The words go to
// the form's status line through `onWords`; field errors the scheduler refused it with go to
// `onRefused`. The wait ends with the form (the timer is cleared on unmount).
import { useCallback, useEffect, useRef, useState } from "react";
import { getHistory, testRunSchedule } from "../../../../../api/scheduler";
import type { FieldErrors } from "../Field";
import { TEST_NOT_TAKEN_WORDS, testResultWords, testStartOutcome } from "../model/resultWords";

export const TEST_POLL_MS = 2000;
export const TEST_POLL_TRIES = 30;

export interface TestRunCallbacks {
  onWords: (words: string) => void;
  onRefused: (byField: FieldErrors) => void;
}

/** `{start(item), isRunning}`: `isRunning` holds from the click until the result (or the give-up). */
export function useTestRun(callbacks: TestRunCallbacks): {
  start: (item: Record<string, unknown>) => Promise<void>;
  isRunning: boolean;
} {
  const [isRunning, setIsRunning] = useState(false);
  const latest = useRef(callbacks);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const isLive = useRef(true);

  useEffect(() => {
    latest.current = callbacks;
  });
  useEffect(() => {
    isLive.current = true;
    return () => {
      isLive.current = false;
      clearTimeout(timer.current);
    };
  }, []);

  const start = useCallback(async (item: Record<string, unknown>) => {
    const wait = () =>
      new Promise<void>((resolve) => (timer.current = setTimeout(resolve, TEST_POLL_MS)));
    setIsRunning(true);
    try {
      const outcome = testStartOutcome(await testRunSchedule(item));
      latest.current.onRefused(outcome.byField);
      latest.current.onWords(outcome.words);
      if (outcome.requestId === null) return;
      for (let tries = 0; tries < TEST_POLL_TRIES; tries += 1) {
        await wait();
        if (!isLive.current) return;
        const runs = await getHistory(`test:${outcome.requestId}`, 1).catch(() => []);
        if (!isLive.current) return;
        if (runs.length > 0) return latest.current.onWords(testResultWords(runs[0]));
      }
      latest.current.onWords(TEST_NOT_TAKEN_WORDS);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (isLive.current) latest.current.onWords(`✗ Can't test it yet: ${message}`);
    } finally {
      if (isLive.current) setIsRunning(false);
    }
  }, []);

  return { start, isRunning };
}
