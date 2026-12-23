// The form's foot row (ds7 3.7): Save, Test run now, Cancel, then the `role="status"` line. On an
// edit Save waits for a change (`nothing changed`); while writes are off both writes carry the
// health check's words as their reason. Cancel with changes asks `Discard your changes?` first
// (the confirm returns focus to Cancel on No by itself). A source with no test run (`testReason`)
// shows its words in place of Test run now.
import { useState } from "react";
import { Button, ConfirmInPlace } from "../../../../ui";
import type { FormMode } from "./model/toItem";
import styles from "./form.module.css";

interface FormFootProps {
  mode: FormMode;
  isDirty: boolean;
  /** The health check's words while writes are off; undefined while they're on. */
  writesOff: string | undefined;
  isSaving: boolean;
  isTesting: boolean;
  status: string;
  /** Why there's no Test run now for this source; undefined: it's offered. */
  testReason?: string;
  onSave: () => void;
  onTest: () => void;
  onCancel: () => void;
}

/** Save, Test run now, Cancel and the status line. */
export function FormFoot({
  mode,
  isDirty,
  writesOff,
  isSaving,
  isTesting,
  status,
  testReason,
  onSave,
  onTest,
  onCancel,
}: FormFootProps) {
  const [isAsking, setIsAsking] = useState(false);
  const saveReason = writesOff ?? (mode === "edit" && !isDirty ? "nothing changed" : undefined);
  return (
    <div className={styles.foot}>
      <Button primary pending={isSaving} quietReason={saveReason} onClick={onSave}>
        Save
      </Button>
      {testReason ? (
        <span className={styles.quiet}>{testReason}</span>
      ) : (
        <Button pending={isTesting} quietReason={writesOff} onClick={onTest}>
          Test run now
        </Button>
      )}
      {isAsking ? (
        <ConfirmInPlace
          question="Discard your changes?"
          onYes={onCancel}
          onNo={() => setIsAsking(false)}
        />
      ) : (
        <Button onClick={() => (isDirty ? setIsAsking(true) : onCancel())}>Cancel</Button>
      )}
      <span role="status" className={styles.status}>
        {isSaving ? "Saving…" : status}
      </span>
    </div>
  );
}
