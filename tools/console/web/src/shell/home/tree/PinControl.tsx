// Pin / Unpin on a manager's row (Home, desktop only). A pinned manager sits in the `Pinned`
// group at the top, in the order pinned. The button's words change with its state, so it needs
// no pressed state of its own; a failure says why under the row. Alt+P presses it.
import { useState } from "react";
import { setPinned } from "../../../api";
import type { AgentNode } from "../../../api";
import { Button } from "../../../ui";
import styles from "./tree.module.css";
import { useFailureWords } from "./useFailureWords";

interface PinControlProps {
  node: AgentNode;
  /** Called after the daemon took the change, so the page can keep keyboard focus on the row's Pin. */
  onChanged: (agentId: string, isPinned: boolean) => void;
}

/** The pin toggle for one manager. */
export function PinControl({ node, onChanged }: PinControlProps) {
  const wordsOf = useFailureWords();
  const [failure, setFailure] = useState<string | null>(null);
  const [isPending, setIsPending] = useState(false);
  const verb = node.pinned ? "Unpin" : "Pin";

  const toggle = async () => {
    setFailure(null);
    setIsPending(true);
    try {
      await setPinned(node.id, !node.pinned);
      onChanged(node.id, !node.pinned);
    } catch (error) {
      setFailure(`Couldn't ${verb.toLowerCase()}: ${wordsOf(error)}`);
    }
    setIsPending(false);
  };

  return (
    <>
      <Button
        ariaLabel={`${verb} ${node.name}`}
        title={node.pinned ? `Unpin ${node.name} (Alt+P)` : `Pin ${node.name} to the top (Alt+P)`}
        pending={isPending}
        onClick={() => void toggle()}
      >
        {verb}
      </Button>
      {failure && (
        <p className={styles.line} role="status">
          {failure}
        </p>
      )}
    </>
  );
}
