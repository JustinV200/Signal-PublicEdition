// The last lines of a log in a plain mono panel (ds4 comms specs 3 and 5, Advanced). A log can
// quote model or session text, so each line is JSX text and nothing in it renders as markup.
import styles from "./comms.module.css";

/** `label` over the log's lines; "nothing logged yet" when there are none. */
export function LogTail({ lines, label }: { lines: readonly string[]; label: string }) {
  return (
    <div>
      <p className={styles.quiet}>{label}</p>
      <div className={`panel ${styles.logTail}`}>
        {lines.length === 0 ? (
          <div>nothing logged yet</div>
        ) : (
          lines.map((line, i) => <div key={i}>{line}</div>)
        )}
      </div>
    </div>
  );
}
