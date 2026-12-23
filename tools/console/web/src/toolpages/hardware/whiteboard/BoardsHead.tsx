// The Whiteboard head line (ds6 spec 2): `On the projector now: <words>`, then Realign
// whiteboard and Full calibrate on the right with their outcome to their left. Full calibrate
// always asks, in place, replacing both buttons. Under the night view both are off (the reason
// is a tooltip; the page says it once in a note). The facts line sits under it while the
// daemon is up.
import { useCallback } from "react";
import type { ActionName, BoardState } from "../../../api";
import { boardViewWords, NIGHT_REASON, NIGHT_VIEW, usePendingActions } from "../../../state";
import { Button, ConfirmInPlace } from "../../../ui";
import { ActionOutcome } from "../shared/ActionOutcome";
import { useActionOutcome } from "../shared/useActionOutcome";
import { HEAD_KEY, isHeadSlot, WHITEBOARD_ACTIONS } from "./boardActions";
import { factsLine } from "./boardFacts";
import type { BoardConfirm } from "./useBoardConfirm";
import styles from "./whiteboard.module.css";

/** The head. */
export function BoardsHead({
  board,
  confirm,
}: {
  board: BoardState | undefined;
  confirm: BoardConfirm;
}) {
  const pending = usePendingActions();
  const request = useCallback((action: ActionName) => confirm.ask(HEAD_KEY, action), [confirm]);
  const outcome = useActionOutcome(WHITEBOARD_ACTIONS, isHeadSlot, request);
  const reason = board?.view === NIGHT_VIEW ? NIGHT_REASON : undefined;
  const asking = confirm.confirm?.key === HEAD_KEY ? confirm.confirm : null;
  const facts = factsLine(board);
  return (
    <div className={styles.head}>
      <div className={styles.headLine}>
        <span>
          On the projector now:{" "}
          <span className={styles.value}>{boardViewWords(board?.view ?? null)}</span>
        </span>
        <span className={styles.headActions}>
          {asking ? (
            <ConfirmInPlace
              question={asking.question}
              onYes={() => {
                asking.run();
                confirm.close();
              }}
              onNo={confirm.close}
              keys="window"
            />
          ) : (
            <>
              <ActionOutcome {...outcome} />
              <Button
                onClick={() => request("board.realign")}
                pending={pending.has("board.realign")}
                quietReason={reason}
              >
                Realign whiteboard
              </Button>
              <Button
                onClick={() => request("board.calibrate")}
                pending={pending.has("board.calibrate")}
                quietReason={reason}
              >
                Full calibrate
              </Button>
            </>
          )}
        </span>
      </div>
      {facts && <p className={styles.facts}>{facts}</p>}
    </div>
  );
}
