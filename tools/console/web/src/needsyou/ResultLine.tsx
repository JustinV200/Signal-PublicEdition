// The result line: a shape and words for what the last action did, and Undo after a Done
// or Snooze. A polite live region, so a screen reader hears it.
import { Button, Mark } from "../ui";
import styles from "./needsyou.module.css";
import type { ResultLine as Result } from "./useResultLine";

export interface ResultLineProps {
  result: Result | null;
  isPending: boolean;
  onUndo: (op: string) => void;
}

/** The line (an empty live region while there is no result). */
export function ResultLine({ result, isPending, onUndo }: ResultLineProps) {
  return (
    <div role="status" className={styles.result}>
      {result && (
        <>
          <Mark shape={result.shape} /> {result.text}
          {result.undoOp && (
            <Button pending={isPending} onClick={() => onUndo(result.undoOp ?? "")}>
              Undo
            </Button>
          )}
        </>
      )}
    </div>
  );
}
