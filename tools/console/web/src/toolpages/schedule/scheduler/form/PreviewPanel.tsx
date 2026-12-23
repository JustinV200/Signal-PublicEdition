// The preview under the trigger fields (ds7 3.2): the plain words in 600 and the next three runs
// in the scheduler's own form (an event has none, so that part is left out), `checking…` while it runs, `No preview until the fields are fixed.`
// while a field is wrong. `aria-live="polite"` so a screen reader hears the words change.
import type { PreviewState } from "./hooks/usePreview";
import { momentWords } from "./model/momentWords";
import styles from "./form.module.css";

/** The preview panel for `preview`. */
export function PreviewPanel({ preview }: { preview: PreviewState }) {
  return (
    <div className={`panel ${styles.preview}`} aria-live="polite">
      {preview.status === "checking" && <span className={styles.quiet}>checking…</span>}
      {preview.status === "invalid" && <span>No preview until the fields are fixed.</span>}
      {preview.status === "failed" && (
        <span>Couldn&apos;t check it: {preview.failure || "no answer"}</span>
      )}
      {preview.status === "ok" && (
        <>
          <strong>{preview.describe}</strong>
          {preview.nextRuns.length > 0 && (
            <>
              <span>Next runs:</span>
              <ul className={styles.runs}>
                {preview.nextRuns.map((run) => (
                  <li key={run}>{momentWords(run)}</li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </div>
  );
}
