// A state in words with its shape before it, in its tone's colour. Used by the
// agent tree, the conversation head and the approval card.
import { Mark } from "../ui";
import styles from "./agents.module.css";
import type { StateLook } from "./stateWords";

/** `▸ working`, `◆ waiting on you`, `✗ error`: the shape repeats the word. */
export function StateLabel({ look }: { look: StateLook }) {
  return (
    <span className={`${styles.state} ${styles[look.tone]}`}>
      <Mark shape={look.shape} />
      <span className={styles.stateWord}>{look.word}</span>
    </span>
  );
}
