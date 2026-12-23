// The live preview of a time trigger (ds7 3.2): 300 ms after the last change the trigger goes to
// `scheduler preview`, which answers the plain words and the next three runs, or the wrong fields
// in words. A reply for an older trigger is dropped. Nothing is set while the effect starts: the
// status reads `checking` whenever the last answer isn't for the trigger now on screen.
import { useEffect, useMemo, useState } from "react";
import { previewTrigger } from "../../../../../api/scheduler";
import type { Checked } from "../../../../../api/scheduler";
import { consoleClockWords } from "../../data/whenWords";

/** How long the trigger must sit still before it is checked. */
export const PREVIEW_DELAY_MS = 300;

export interface PreviewState {
  status: "checking" | "ok" | "invalid" | "failed";
  describe: string;
  nextRuns: string[];
  /** How an event trigger is watched (null for a time trigger or while not `ok`). */
  checked: Checked | null;
  /** The scheduler's words by key (`trigger.cron`) while `invalid`. */
  errors: Record<string, string>;
  /** Why the check itself couldn't be made while `failed`. */
  failure: string;
}

const CHECKING: PreviewState = {
  status: "checking",
  describe: "",
  nextRuns: [],
  checked: null,
  errors: {},
  failure: "",
};

/** The preview for `trigger` (changing it restarts the 300 ms wait). With `isEnabled` false it asks nothing and reads `checking`. */
export function usePreview(trigger: Record<string, unknown>, isEnabled = true): PreviewState {
  const key = JSON.stringify(trigger);
  const [answer, setAnswer] = useState<{ key: string; state: PreviewState } | null>(null);

  useEffect(() => {
    if (!isEnabled) return;
    let isCurrent = true;
    const timer = setTimeout(() => {
      previewTrigger(JSON.parse(key) as Record<string, unknown>).then(
        (reply) => {
          if (!isCurrent) return;
          const state: PreviewState = reply.ok
            ? {
                ...CHECKING,
                status: "ok",
                describe: consoleClockWords(reply.describe),
                nextRuns: reply.nextRuns,
                checked: reply.checked,
              }
            : {
                ...CHECKING,
                status: Object.keys(reply.errors).length ? "invalid" : "failed",
                errors: reply.errors,
                failure: reply.error,
              };
          setAnswer({ key, state });
        },
        (error: unknown) => {
          if (!isCurrent) return;
          const failure = error instanceof Error ? error.message : String(error);
          setAnswer({ key, state: { ...CHECKING, status: "failed", failure } });
        },
      );
    }, PREVIEW_DELAY_MS);
    return () => {
      isCurrent = false;
      clearTimeout(timer);
    };
  }, [key, isEnabled]);

  return useMemo(() => (answer?.key === key ? answer.state : CHECKING), [answer, key]);
}
