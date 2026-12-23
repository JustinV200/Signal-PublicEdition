// The line on an approval or question card saying a yes through Main won't work (`cardNote`).
import styles from "./mark.module.css";

/** Nothing without a note. */
export function CardMarkNote({ note }: { note?: string | null }) {
  return note ? <p className={styles.note}>{note}</p> : null;
}
