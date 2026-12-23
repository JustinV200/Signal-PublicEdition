// `Line up the board` (the Whiteboard's Camera and fit section): the status line and four
// steps that take the owner from an unaligned camera to a fitted board, with the outline
// check and the find-edges-again fix the head's buttons don't cover. Buttons run the console's
// fixed actions (no argument from the page); Full calibrate asks first, in place of its button.
import { useCallback } from "react";
import type { ReactNode } from "react";
import type { ActionName } from "../../../../api";
import { NIGHT_REASON, NIGHT_VIEW, usePendingActions, useStore } from "../../../../state";
import { Button, ConfirmInPlace, Mark } from "../../../../ui";
import { ActionOutcome } from "../../shared/ActionOutcome";
import { useActionOutcome } from "../../shared/useActionOutcome";
import { isStepsSlot, STEPS_KEY, WHITEBOARD_ACTIONS } from "../boardActions";
import { useBoardConfirm } from "../useBoardConfirm";
import { afterCalibrateReason, alignStatus, STEP_WORDS, STEPS_NOTE } from "./alignWords";
import styles from "./settings.module.css";

/** One step: its title, its words, and its button(s) below. */
function Step({ index, children }: { index: number; children: ReactNode }) {
  const { title, body } = STEP_WORDS[index];
  return (
    <li className={styles.step}>
      <span className={styles.stepTitle}>{title}</span>
      <span className={styles.stepBody}>{body}</span>
      <span className={styles.stepButtons}>{children}</span>
    </li>
  );
}

/** The block. */
export function AlignSteps() {
  const { state, dispatch } = useStore();
  const pending = usePendingActions();
  const confirm = useBoardConfirm();
  const board = state.server?.board;
  const request = useCallback((action: ActionName) => confirm.ask(STEPS_KEY, action), [confirm]);
  const outcome = useActionOutcome(WHITEBOARD_ACTIONS, isStepsSlot, request);
  const status = alignStatus(board);
  const nightReason = board?.view === NIGHT_VIEW ? NIGHT_REASON : undefined;
  const lateReason = afterCalibrateReason(board);
  const asking = confirm.confirm?.key === STEPS_KEY ? confirm.confirm : null;
  const run = (action: ActionName, label: string, disabledReason?: string) => (
    <Button
      onClick={() => request(action)}
      pending={pending.has(action)}
      quietReason={nightReason}
      disabledReason={disabledReason}
    >
      {label}
    </Button>
  );
  return (
    <div className={styles.steps}>
      <h4 className={styles.stepsHead}>Line up the board</h4>
      <p className={styles.status}>
        <Mark shape={status.shape} /> {status.words}
      </p>
      <ol className={styles.stepList}>
        <Step index={0}>
          <Button onClick={() => dispatch({ type: "view", view: "system" })}>
            Open camera: Settings &gt; Advanced &gt; Devices
          </Button>
        </Step>
        <Step index={1}>
          {asking ? (
            <ConfirmInPlace
              question={asking.question}
              onYes={() => {
                asking.run();
                confirm.close();
              }}
              onNo={confirm.close}
              keys="inside"
            />
          ) : (
            run("board.calibrate", "Full calibrate")
          )}
        </Step>
        <Step index={2}>{run("board.outline", "Show outline", lateReason)}</Step>
        <Step index={3}>{run("board.fit", "Find edges again", lateReason)}</Step>
      </ol>
      <ActionOutcome {...outcome} />
      <p className={styles.note}>{STEPS_NOTE}</p>
    </div>
  );
}
