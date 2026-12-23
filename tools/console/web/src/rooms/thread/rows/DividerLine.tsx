// The line above the first unread message.
import styles from "../thread.module.css";

/** A separator holding `words`, e.g. `3 new`. */
export function DividerLine({ words }: { words: string }) {
  return (
    // A separator's content isn't read out, so it is named too.
    <div className={styles.divider} role="separator" aria-label={words}>
      {words}
    </div>
  );
}
