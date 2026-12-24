// "Couldn't read …" with its Check again, for the list and for the form's two pickers. The
// button stays on while it works, so it keeps focus, as Settings > Models' does.
import { useEffect, useRef } from "react";
import { Button, isFocusLost, Mark } from "../../../ui";
import styles from "./named.module.css";

interface ReadProblemProps {
  /** What couldn't be read, as in "your folders". */
  what: string;
  error: string;
  isChecking: boolean;
  onCheck: () => void;
  /** The control that takes focus when a check pressed here works and this line goes. */
  controlId?: string;
}

export function ReadProblem({ what, error, isChecking, onCheck, controlId }: ReadProblemProps) {
  const wasPressed = useRef(false);
  useEffect(
    () => () => {
      if (wasPressed.current && controlId && isFocusLost())
        document.getElementById(controlId)?.focus();
    },
    [controlId],
  );
  const check = () => {
    if (isChecking) return;
    wasPressed.current = true;
    onCheck();
  };

  return (
    <p className={styles.problem}>
      {/* The button is outside, so its changing label isn't read out as a new alert. */}
      <span role="alert">
        <Mark shape="cross" /> Couldn&apos;t read {what}: {error}
      </span>{" "}
      <Button onClick={check}>{isChecking ? "Checking…" : "Check again"}</Button>
    </p>
  );
}
