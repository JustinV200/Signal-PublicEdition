// The preview of the picked board (ds6 spec 2): its name (with `on the projector now` while it
// is up), description, save time, one primary button (or `Show live version` beside `Show saved
// copy`), and a caption. A button runs through the page's confirm: a question replaces the
// buttons in place. The outcome lands under them, for this row only. Text nodes only: a name or
// description comes from the daemon.
// TODO: show a thumbnail when the daemon serves one.
import { useCallback } from "react";
import type { ActionName } from "../../../api";
import { boardButtons, usePendingActions } from "../../../state";
import type { BoardRowInfo } from "../../../state";
import { formatRelative } from "../../../time";
import { Button, ConfirmInPlace } from "../../../ui";
import { ActionOutcome } from "../shared/ActionOutcome";
import { useActionOutcome } from "../shared/useActionOutcome";
import type { ActionOrigin } from "../shared/outcomeFor";
import { WHITEBOARD_ACTIONS } from "./boardActions";
import type { BoardConfirm } from "./useBoardConfirm";
import styles from "./whiteboard.module.css";

interface BoardPreviewProps {
  row: BoardRowInfo;
  rowKey: string;
  showing: boolean;
  now: number;
  /** Whether the projector shows the night view, so a board sent stays hidden. */
  isNight: boolean;
  confirm: BoardConfirm;
}

const SEND_CAPTION = "Puts this board on the projector now, replacing what is showing.";
const TASKS_CAPTION = "Redraws it from the live tasks and puts it on the projector.";
const TODO_CAPTION = "Redraws it from the live to-do list and puts it on the projector.";
const LIVE_CAPTION = "Redraws it from live data and puts it on the projector.";
const NIGHT_CAPTION = "Night view is on: boards you send stay hidden until it ends.";

/** What the primary button does for `row`, in the words of its refresher. */
function captionFor(row: BoardRowInfo, isNight: boolean): string {
  if (isNight) return NIGHT_CAPTION;
  if (!row.updateArgs) return SEND_CAPTION;
  if (row.refresher === "tasks") return TASKS_CAPTION;
  if (row.refresher === "todo") return TODO_CAPTION;
  return LIVE_CAPTION;
}

/** The preview beside the list. */
export function BoardPreview({ row, rowKey, showing, now, isNight, confirm }: BoardPreviewProps) {
  const pending = usePendingActions();
  const isThisRow = useCallback(
    (origin: ActionOrigin) =>
      // A save's two buttons name it; the fixed rows have no name.
      origin.args?.name === row.args?.name &&
      (origin.action === row.action ||
        (origin.action === "board.update" && row.args?.name !== undefined)),
    [row],
  );
  const retry = useCallback(
    (action: ActionName, args?: BoardRowInfo["args"]) => confirm.ask(rowKey, action, args),
    [confirm, rowKey],
  );
  const outcome = useActionOutcome(WHITEBOARD_ACTIONS, isThisRow, retry);
  const asking = confirm.confirm?.key === rowKey ? confirm.confirm : null;
  return (
    <section className={styles.preview} aria-label="board preview">
      <div className={styles.previewName}>
        {row.name}
        {showing && <span className={styles.previewTag}>on the projector now</span>}
      </div>
      <p className={styles.description}>{row.description ?? "No description saved."}</p>
      {row.updatedAt !== null && (
        <p className={styles.previewMeta}>saved {formatRelative(row.updatedAt, now)}</p>
      )}
      <div className={styles.actions}>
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
          boardButtons(row).map((button) => (
            <Button
              key={button.label}
              primary={button.primary}
              onClick={() => confirm.ask(rowKey, button.action, button.args)}
              pending={pending.has(button.action)}
              disabledReason={row.disabledReason}
            >
              {button.label}
            </Button>
          ))
        )}
      </div>
      <ActionOutcome {...outcome} />
      {!row.disabledReason && <p className={styles.caption}>{captionFor(row, isNight)}</p>}
    </section>
  );
}
