// The mail digest page's Last run block (ds4 comms spec 3): the last run as a word and a mark,
// Run now (asks in place; off while a run is going), a failed run's fix, a refused start's
// words and the next scheduled run. Starting a run is the page's one action.
import { useState } from "react";
import { Button } from "../../../ui";
import type { ListState } from "../../frame";
import { StateTag, styles } from "../shared";
import { lastRunLook, nextRun, TASK_NAME } from "./digestWords";
import { RunNowConfirm } from "./RunNowConfirm";
import type { DigestData } from "./parse";
import digest from "./digest.module.css";

const LOG_FILE = "tools/mail-digest/.state/mail-digest.log";
const RUNNING_REASON = "a run is already going";

/** The block; `now` (epoch ms) words the times. */
export function LastRunBlock({
  view,
  now,
  state,
}: {
  view: DigestData;
  now: number;
  state: ListState;
}) {
  const [isConfirming, setIsConfirming] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const look = lastRunLook(view, now);
  const next = nextRun(view.runTimes, now);
  return (
    <div className={digest.lastRun}>
      <p className={digest.lead}>
        <b>Last run</b> <StateTag shape={look.shape} word={look.word} />
        {look.facts && <span className={styles.quiet}>{look.facts}</span>}
        <span className={digest.acts}>
          {isConfirming ? (
            <RunNowConfirm
              onClose={() => setIsConfirming(false)}
              onStarted={state.refresh}
              onRefused={setRefusal}
            />
          ) : (
            <Button
              quietReason={view.runningSince ? RUNNING_REASON : undefined}
              onClick={() => {
                setRefusal(null);
                setIsConfirming(true);
              }}
            >
              Run now
            </Button>
          )}
        </span>
      </p>
      {view.failures > 0 && !view.runningSince && (
        <p className={styles.quiet}>
          <b>Fix:</b> See <code>{LOG_FILE}</code>, then run it again. The announcements it owed are
          spoken on the next run that works.
        </p>
      )}
      {refusal && <p className={styles.warnline}>failed: {refusal}</p>}
      {next && (
        <p className={styles.quiet}>
          Next scheduled run: {next} · {TASK_NAME}
        </p>
      )}
    </div>
  );
}
