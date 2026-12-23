// What the last vault action did, as a `role="status"` line: a mark and a word (done or not saved)
// and then the console's sentence. Never colour alone. The sentence is text.
import { StateTag } from "../../shared";
import styles from "../form/form.module.css";
import type { VaultOutcome } from "./vaultActions";

/** The line; `pending` words replace an outcome while the vault's window is open. */
export function OutcomeLine({
  outcome,
  pending,
}: {
  outcome: VaultOutcome | null;
  pending?: string;
}) {
  if (pending) {
    return (
      <p role="status" className={styles.outcome}>
        {pending}
      </p>
    );
  }
  if (!outcome) return null;
  return (
    <p role="status" className={styles.outcome}>
      <StateTag
        shape={outcome.ok ? "check" : "cross"}
        word={outcome.ok ? "done" : "not saved"}
        tone={outcome.ok ? undefined : "error"}
      />
      <span>{outcome.words}</span>
    </p>
  );
}
