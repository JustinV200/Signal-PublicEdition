// What happened to the press, in words, with the one thing to do about it: stop checking, or
// open the new manager.
import { Button } from "../../../ui";
import styles from "./start.module.css";
import type { StartPhase } from "./startStore";
import { STARTED_NOTE, statusLine, STOP_NOTE } from "./startWords";

/** A send to an agent the tree doesn't list could end up with Main, so `Open` waits for it. */
const NOT_LISTED = "It isn't in the list of agents yet, or it was closed.";

export interface StartStatusProps {
  phase: StartPhase;
  /** The tree lists the started manager. */
  isListed: boolean;
  onStop: () => void;
  onOpen: (agent: string) => void;
  onStartAnother: () => void;
}

export function StartStatus(props: StartStatusProps) {
  const { phase, isListed, onStop, onOpen, onStartAnother } = props;
  const isOut = phase.name === "sending" || phase.name === "checking";
  return (
    <div className={styles.status}>
      {/* Always there, so a screen reader hears each change. */}
      <p role="status">{statusLine(phase)}</p>
      {isOut && (
        <>
          <Button onClick={onStop}>Stop checking</Button>
          <p className={styles.hint}>{STOP_NOTE}</p>
        </>
      )}
      {phase.name === "started" && (
        <>
          <Button
            primary
            disabledReason={isListed ? undefined : NOT_LISTED}
            onClick={() => onOpen(phase.agent)}
          >
            Open
          </Button>
          <Button onClick={onStartAnother}>Start another</Button>
          <p className={styles.hint}>{STARTED_NOTE}</p>
        </>
      )}
    </div>
  );
}
