// The console's one copy-to-clipboard control: a Button, a note beside it,
// and a fallback. A click writes the text (useCopy); a failed write shows the
// text in a read-only box, focused and selected, for Ctrl+C by hand.
import { Button } from "../Button";
import styles from "./copy.module.css";
import { COPY_FAILED_NOTE, CopyFallback } from "./CopyFallback";
import { useCopy } from "./useCopy";

export interface CopyButtonProps {
  /** Exactly what lands on the clipboard; a function is asked at the click, for text that holds the time. */
  text: string | (() => string);
  /** The button's label; `Copy` unless set. */
  label?: string;
  /** Beside the button before any click, e.g. why this is copied rather than sent. */
  note?: string;
  /** Beside the button after a good copy; `Copied.` unless set. */
  copiedNote?: string;
}

/** Copies `text` on click and says how it went; on failure, selects it in a box instead. */
export function CopyButton({
  text,
  label = "Copy",
  note,
  copiedNote = "Copied.",
}: CopyButtonProps) {
  const { outcome, copiedText, copy } = useCopy();
  const words = { idle: note, copied: copiedNote, failed: COPY_FAILED_NOTE }[outcome];
  return (
    <span className={styles.copy}>
      <span className={styles.row}>
        <Button onClick={() => copy(typeof text === "string" ? text : text())}>{label}</Button>
        <span role="status" className={styles.note}>
          {words}
        </span>
      </span>
      {outcome === "failed" && <CopyFallback text={copiedText} />}
    </span>
  );
}
