// An agent's waits under its row in Home's tree (ds1 4.2): `◐ Waiting for: PR #42 merges · next
// check 14:05` with Cancel, which asks in place and then ends the wait. Texts from the agent are
// text. The list stops clicks, since the tree's click handler would move focus to the composer.
import { useState } from "react";
import { cancelWait } from "../../../../api/scheduler";
import type { Wait } from "../../../../api/scheduler";
import { Button, ConfirmInPlace, Mark } from "../../../../ui";
import styles from "./waits.module.css";
import { waitLine } from "./waitWords";

const CANCEL_TITLE = "Cancel this wait; the agent's task goes on";

interface WaitListProps {
  waits: readonly Wait[];
  /** The agent's name, for the confirm's words. */
  agentName: string;
  /** Called after a cancel worked, to read the waits again. */
  onChanged: () => void;
}

function WaitRow({
  wait,
  agentName,
  onChanged,
}: {
  wait: Wait;
  agentName: string;
  onChanged: () => void;
}) {
  const [isConfirming, setIsConfirming] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const line = waitLine(wait, new Date());

  const cancel = async () => {
    try {
      await cancelWait(wait.id);
      onChanged();
    } catch (error) {
      setFailure(error instanceof Error ? error.message : String(error));
    }
    setIsConfirming(false);
  };

  return (
    <li className={styles.wait}>
      <span className={styles.line}>
        <Mark shape="half" />
        <span className={styles.lead}>Waiting for:</span>
        <span className={styles.what}>{line.what}</span>
        {line.tail && <span className={styles.lead}>· {line.tail}</span>}
      </span>
      <span className={styles.acts}>
        {isConfirming ? (
          <ConfirmInPlace
            question={`Cancel this wait? ${agentName} won't be told when it happens.`}
            onYes={cancel}
            onNo={() => setIsConfirming(false)}
          />
        ) : (
          <Button
            title={CANCEL_TITLE}
            onClick={() => {
              setFailure(null);
              setIsConfirming(true);
            }}
          >
            Cancel
          </Button>
        )}
      </span>
      {failure && (
        <span className={styles.failed}>
          <Mark shape="cross" /> failed: {failure}
        </span>
      )}
    </li>
  );
}

/** The waits of one agent; nothing when it has none. */
export function WaitList({ waits, agentName, onChanged }: WaitListProps) {
  if (waits.length === 0) return null;
  return (
    // The click only stops here: the tree's handler would otherwise move focus to the composer.
    <ul
      className={styles.waits}
      aria-label={`${agentName}'s waits`}
      onClick={(event) => event.stopPropagation()}
    >
      {waits.map((wait) => (
        <WaitRow key={wait.id} wait={wait} agentName={agentName} onChanged={onChanged} />
      ))}
    </ul>
  );
}
