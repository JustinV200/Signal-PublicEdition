// The block shown when profile.md already holds a different answer to a question: both lines as
// text (the old one and the new one), `Replace` to swap exactly that line and `Keep the old
// answer` to drop the new one. Both lines carry the job form's own words, so they are text only.
import { Button, Mark } from "../../../../ui";
import styles from "./questions.module.css";

export interface ConflictDiffProps {
  old: string;
  next: string;
  isPending: boolean;
  onReplace: () => void;
  onKeep: () => void;
}

/** The two lines and the two choices. */
export function ConflictDiff({ old, next, isPending, onReplace, onKeep }: ConflictDiffProps) {
  return (
    <div role="alert" className={styles.conflict}>
      <p className={styles.strong}>
        <Mark shape="diamond" /> profile.md already has a different answer
      </p>
      <p className={styles.diffLabel}>profile.md already has:</p>
      <code className={styles.diffLine}>{old}</code>
      <p className={styles.diffLabel}>Replace with:</p>
      <code className={styles.diffLine}>{next}</code>
      <div className={styles.actions}>
        <Button primary pending={isPending} onClick={onReplace}>
          Replace
        </Button>
        <Button onClick={onKeep}>Keep the old answer</Button>
      </div>
    </div>
  );
}
