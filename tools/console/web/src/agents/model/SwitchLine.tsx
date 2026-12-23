// The line under an agent's row while it moves to another source's model, and after a move that
// didn't happen. The words are the daemon's, so the desktop and the phone say the same.
import type { AgentNode } from "../../api";
import { Mark } from "../../ui";
import styles from "./model.module.css";
import { isSwitching } from "./modelWords";

interface SwitchLineProps {
  node: AgentNode;
  /** Words for a press the daemon never answered, shown when it has no line of its own. */
  failure?: string;
}

/** The line, or nothing. */
export function SwitchLine({ node, failure }: SwitchLineProps) {
  const text = node.modelSwitch?.text ?? failure;
  if (!text) return null;
  return (
    <p className={styles.switchLine} role="status">
      <Mark shape={isSwitching(node) ? "half" : "cross"} /> {text}
    </p>
  );
}
