// The line above the composer's box row: a refusal (an alert, the draft stays)
// or a plain line, such as which same-named skill Send will run or why nothing
// can be sent.
import { Mark } from "../../../ui";
import styles from "./composer.module.css";

interface ComposerNoticeProps {
  error: string | null;
  line: string | null;
  /** The line's id, for the box to point at when it says why nothing can be sent. */
  lineId?: string;
}

/** The alert or the line; nothing when there is neither. An alert wins. */
export function ComposerNotice({ error, line, lineId }: ComposerNoticeProps) {
  if (error) {
    return (
      <p role="alert" className={styles.alert}>
        <Mark shape="cross" />
        {error}
      </p>
    );
  }
  if (!line) return null;
  return (
    <p id={lineId} className={styles.notice}>
      {line}
    </p>
  );
}
