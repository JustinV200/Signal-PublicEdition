// The job hunt summary line (ds5 2): the run's state, its times and the day's count on the left,
// and `Run now` or `Stop run` on the right. Run now waits on the server (it answers once the
// run's log appears), so the button reads `Working…` meanwhile. Stop asks in place first.
import { useState } from "react";
import { postToolAction } from "../../../api";
import { Button, ConfirmInPlace } from "../../../ui";
import type { ListState } from "../../frame";
import styles from "../desk.module.css";
import { StateTag } from "../shared";
import { runButton, runLine } from "./jobhuntWords";
import type { JobhuntView } from "./parse";
import { failureWords, useRunNow } from "./useRunNow";

const STOP_PATH = "/api/tools/jobhunt/stop";
const STOP_QUESTION = "Stop the run? Its current application is left partial.";

/** The line, its button and any failure under it. */
export function RunLine({ view, state }: { view: JobhuntView; state: ListState }) {
  const run = useRunNow(state);
  const [isConfirming, setIsConfirming] = useState(false);
  const [stopFailure, setStopFailure] = useState<string | null>(null);
  const line = runLine(view);
  const button = runButton(view);
  const failure = run.failure ?? stopFailure;

  /** Posts the stop; a failure is worded under the line and never thrown. */
  const stop = async () => {
    setStopFailure(null);
    try {
      await postToolAction(STOP_PATH, {});
    } catch (error) {
      setStopFailure(failureWords("couldn't stop", error));
    }
    state.refresh();
  };

  return (
    <>
      <div className={styles.summary}>
        <p>
          <StateTag shape={line.shape} word={line.word} />
          {line.rest && ` · ${line.rest}`}
        </p>
        <span className={styles.acts}>
          {button.kind === "run" && (
            <Button
              pending={run.isStarting}
              disabledReason={button.disabledReason}
              onClick={() => void run.start()}
            >
              Run now
            </Button>
          )}
          {button.kind === "stop" && !isConfirming && (
            <Button onClick={() => setIsConfirming(true)}>Stop run</Button>
          )}
          {button.kind === "stop" && isConfirming && (
            <ConfirmInPlace
              question={STOP_QUESTION}
              onYes={async () => {
                await stop();
                setIsConfirming(false);
              }}
              onNo={() => setIsConfirming(false)}
            />
          )}
        </span>
      </div>
      {failure && <p className={styles.errorWords}>{failure}</p>}
    </>
  );
}
