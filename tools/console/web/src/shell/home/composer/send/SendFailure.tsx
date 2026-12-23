// The line under the box when a send threw: why, in words, and Retry.
import { Button, Mark } from "../../../../ui";
import styles from "../composer.module.css";

interface SendFailureProps {
  words: string;
  /** Why nothing can be sent now; greys Retry. */
  offReason?: string;
  onRetry(): void;
}

/** `Not sent: <words>` with a Retry button. */
export function SendFailure({ words, offReason, onRetry }: SendFailureProps) {
  return (
    <div className={styles.failure}>
      <span role="alert">
        <Mark shape="cross" />
        {` Not sent: ${words}`}
      </span>
      <Button offReason={offReason} onClick={onRetry}>
        Retry
      </Button>
    </div>
  );
}
