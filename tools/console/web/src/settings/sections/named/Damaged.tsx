// The file holding the named managers is damaged: say so, and offer the way back. The line says
// it comes before adding one, since Add is off and gives its reason only in a tooltip.
import { useRef, useState } from "react";
import { restoreNamedManagers } from "../../../api";
import { Button, ConfirmInPlace, Mark } from "../../../ui";
import { useFocusAfter } from "./focusBack";
import styles from "./named.module.css";

const DAMAGED = "The file with your named managers is damaged, so none of them can start.";
const RESTORE_FIRST = "Restore the last good copy before you add a manager.";
const EMPTY_FIRST =
  "There is no good copy to restore, so start with an empty list before you add a manager.";

interface DamagedProps {
  hasLastGood: boolean;
  /** The file is good again, from the last good copy or empty. */
  onFixed: (hasCopy: boolean) => void;
}

export function Damaged({ hasLastGood, onFixed }: DamagedProps) {
  const [isAsking, setIsAsking] = useState(false);
  const [isBusy, setIsBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const buttonsRef = useRef<HTMLDivElement>(null);
  useFocusAfter(isBusy, buttonsRef);

  const restore = async () => {
    setIsBusy(true);
    setProblem(null);
    try {
      onFixed(await restoreNamedManagers());
    } catch (failure) {
      setProblem(failure instanceof Error ? failure.message : String(failure));
    }
    setIsBusy(false);
    setIsAsking(false);
  };

  return (
    <div className={styles.damaged}>
      <p className={styles.problem} role="alert">
        <Mark shape="cross" /> {DAMAGED} {hasLastGood ? RESTORE_FIRST : EMPTY_FIRST}
      </p>
      <div ref={buttonsRef} className={styles.buttons}>
        {hasLastGood && (
          <Button primary pending={isBusy} onClick={() => void restore()}>
            Restore the last good copy
          </Button>
        )}
        {!hasLastGood && !isAsking && (
          <Button onClick={() => setIsAsking(true)}>Start with an empty list</Button>
        )}
        {!hasLastGood && isAsking && (
          <ConfirmInPlace
            question="Start with an empty list? There is no good copy; the damaged file is kept."
            onYes={restore}
            onNo={() => setIsAsking(false)}
          />
        )}
      </div>
      {problem && (
        <p className={styles.problem} role="alert">
          <Mark shape="cross" /> Not restored: {problem}
        </p>
      )}
    </div>
  );
}
