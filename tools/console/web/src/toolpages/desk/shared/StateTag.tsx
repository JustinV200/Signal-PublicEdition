// A state as the desk pages write it: a `ui/Mark` and the word, together in the label column.
// The word always shows, so the colour (the tone) only repeats it; none carries meaning alone.
import { Mark } from "../../../ui";
import type { MarkShape } from "../../../ui";
import styles from "../desk.module.css";

interface StateTagProps {
  shape: MarkShape;
  word: string;
  /** Repeats the word in a state colour (`error` for a failure); none leaves it in the text colour. */
  tone?: "error";
}

/** `<Mark> word`. */
export function StateTag({ shape, word, tone }: StateTagProps) {
  return (
    <span className={tone === "error" ? `${styles.tag} ${styles.toneError}` : styles.tag}>
      <Mark shape={shape} /> {word}
    </span>
  );
}
