// The dialog's head: a `?`, `Question from <asker>` (the name opens that
// agent's conversation, when there is one), `1 of N` when more wait, and Hide.
import { Button } from "../../ui";
import styles from "./dialog.module.css";

interface QuestionHeaderProps {
  /** The id the dialog's `aria-labelledby` points at. */
  titleId: string;
  agentName: string;
  /** How many questions wait in all; `1 of N` shows above 1. */
  total: number;
  /** Absent when there is no agent to open: the name is then plain text. */
  onShowAgent?: () => void;
  onHide: () => void;
}

/** The dialog's header row. */
export function QuestionHeader({
  titleId,
  agentName,
  total,
  onShowAgent,
  onHide,
}: QuestionHeaderProps) {
  return (
    <div className={styles.head}>
      <span aria-hidden="true" className={styles.mark}>
        ?
      </span>
      <span id={titleId} className={styles.title}>
        Question from{" "}
        {onShowAgent ? (
          <button type="button" className={styles.asker} onClick={onShowAgent}>
            {agentName}
          </button>
        ) : (
          agentName
        )}
      </span>
      {total > 1 && <span className={styles.count}>1 of {total}</span>}
      <span className={styles.hide}>
        <Button expanded onClick={onHide}>
          Hide
        </Button>
      </span>
    </div>
  );
}
