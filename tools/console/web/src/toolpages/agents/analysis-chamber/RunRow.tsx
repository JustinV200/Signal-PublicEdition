// One analysis run (ds3 agents spec 3): the status tag, the question (two lines at most,
// the full text as its tooltip) and its percent; the five-phase strip; run id, update
// time, personal or publishable and a failed run's error; then Details, Cancel, Ask Main
// and Hide right of line 1 (under the row while Cancel asks, and on narrow screens). A hidden
// run (shown again by Show hidden) carries the word `hidden` and Unhide instead of Hide. The
// bottom hairline is the progress bar. All text from the chamber is text.
import { useState } from "react";
import type { CSSProperties } from "react";
import { formatClock } from "../../../time";
import { Button, Mark } from "../../../ui";
import type { ListState } from "../../frame";
import { CancelConfirm } from "./CancelConfirm";
import type { Run } from "./parse";
import { RunDetails } from "./RunDetails";
import { canCancel, phaseStrip, runLook } from "./runWords";
import styles from "./chamber.module.css";

const MAX_PCT = 100;

interface RunRowProps {
  run: Run;
  state: ListState;
  isHidden: boolean;
  onHide: () => void;
  onUnhide: () => void;
}

/** The row for `run`. */
export function RunRow({ run, state, isHidden, onHide, onUnhide }: RunRowProps) {
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [isConfirming, setIsConfirming] = useState(false);
  const [cancelError, setCancelError] = useState<string | null>(null);
  const look = runLook(run.status);
  const percent = run.percent ?? 0;

  return (
    <li
      className={styles.row}
      style={{ "--pct": `${Math.min(MAX_PCT, percent)}%` } as CSSProperties}
    >
      <div className={styles.line1}>
        <span className={styles.tag}>
          <span className={styles.tagState}>
            <Mark shape={look.mark} /> {look.word}
          </span>
          {run.status === "queued" && run.queuePosition !== null && (
            <span className={styles.queue}>#{run.queuePosition} in the queue</span>
          )}
        </span>
        <span className={styles.question} title={run.question}>
          {run.question}
        </span>
        <span className={styles.pct}>{run.percent === null ? "" : `${run.percent}%`}</span>
        <span className={styles.phases}>
          {phaseStrip(run).map(({ phase, mark, isCurrent }) => (
            <span key={phase} className={isCurrent ? styles.current : styles.phase}>
              <Mark shape={mark} /> {phase}
            </span>
          ))}
        </span>
        <span className={styles.meta}>
          {isHidden && <span className={styles.hiddenWord}>hidden</span>}
          <span>
            run <code>{run.runId}</code>
          </span>
          {run.updatedAt && <span>updated {formatClock(run.updatedAt)}</span>}
          <span
            title={run.personal ? "kept personal: never published" : "may be published once done"}
          >
            {run.personal ? "personal" : "publishable"}
          </span>
          {run.status === "failed" && (
            <span className={styles.error}>
              <Mark shape="cross" /> failed: {run.lastError ?? "no reason given"}
            </span>
          )}
        </span>
        {run.status === "awaiting_approval" && (
          <span className={styles.caption}>Main approves plans: ask it to show you this one.</span>
        )}
        <span className={isConfirming ? `${styles.acts} ${styles.asking}` : styles.acts}>
          {isConfirming ? (
            <CancelConfirm
              runId={run.runId}
              onClose={() => setIsConfirming(false)}
              onCancelled={state.refresh}
              onFailed={setCancelError}
            />
          ) : (
            <>
              <Button expanded={isDetailsOpen} onClick={() => setIsDetailsOpen((open) => !open)}>
                Details
              </Button>
              {canCancel(run.status) && (
                <Button
                  onClick={() => {
                    setCancelError(null);
                    setIsConfirming(true);
                  }}
                >
                  Cancel
                </Button>
              )}
              <Button onClick={() => state.askMain(`About analysis run ${run.runId}: `)}>
                Ask Main
              </Button>
              {isHidden ? (
                <Button onClick={onUnhide} title="Show this run in the list again.">
                  Unhide
                </Button>
              ) : (
                <Button onClick={onHide} title="Hide this run from this list. Nothing is deleted.">
                  Hide
                </Button>
              )}
            </>
          )}
        </span>
        {cancelError && (
          <span className={styles.error}>
            <Mark shape="cross" /> failed: {cancelError}
          </span>
        )}
        {isDetailsOpen && (
          <div className={`anim-rise ${styles.detailSlot}`}>
            <RunDetails runId={run.runId} isPersonal={run.personal} runState={run.status} />
          </div>
        )}
      </div>
    </li>
  );
}
