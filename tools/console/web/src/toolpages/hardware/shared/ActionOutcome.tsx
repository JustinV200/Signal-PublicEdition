// What a button just did, beside the button (ds6 spec 0): `✓ <words>` or
// `✗ failed: <words>` with Retry and Dismiss, in a `role="status"`. A done action with
// no words (a successful Sleep now: the screens going dark say it) shows nothing.
// A failure takes focus to Retry when focus was lost (the button it came from is busy or gone).
// The words come from a tool or the server, so they are text nodes only.
import { useEffect, useRef } from "react";
import { Button, isFocusLost, Mark } from "../../../ui";
import styles from "./hardware.module.css";
import type { ActionOutcomeControls } from "./useActionOutcome";

/** The outcome of one slot, or nothing. */
export function ActionOutcome({ outcome, dismiss, retry }: ActionOutcomeControls) {
  const failedRef = useRef<HTMLSpanElement>(null);
  const failedId = outcome?.status === "failed" ? outcome.rowId : null;
  useEffect(() => {
    if (failedId && isFocusLost()) failedRef.current?.querySelector("button")?.focus();
  }, [failedId]);
  if (!outcome || (outcome.status === "done" && !outcome.words)) return null;
  if (outcome.status === "done") {
    return (
      <span className={styles.outcome} role="status">
        <span className={styles.ok}>
          <Mark shape="check" /> {outcome.words}
        </span>
      </span>
    );
  }
  return (
    <span ref={failedRef} className={styles.outcome} role="status">
      <span className={styles.fail}>
        <Mark shape="cross" /> failed: {outcome.words}
      </span>
      <Button onClick={retry}>Retry</Button>
      <Button onClick={dismiss}>Dismiss</Button>
    </span>
  );
}
