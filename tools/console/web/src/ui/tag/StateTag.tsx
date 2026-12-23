// The state word with its mark that opens a row (comms pages, rooms): the colour only repeats
// the word and the shape, so nothing here carries meaning by colour alone.
import { Mark } from "../Mark";
import type { MarkShape } from "../Mark";
import styles from "./tag.module.css";

export interface StateTagProps {
  shape: MarkShape;
  word: string;
  /** 600 weight: a row's own state. Off for a fact inside a line of words. */
  isStrong?: boolean;
  /** A long line of words may wrap. */
  wraps?: boolean;
}

/** `<mark> <word>` as one unit, non-wrapping unless `wraps`. */
export function StateTag({ shape, word, isStrong = false, wraps = false }: StateTagProps) {
  const classes = [styles.tag, isStrong && styles.strong, wraps && styles.wraps].filter(Boolean);
  return (
    <span className={classes.join(" ")}>
      <Mark shape={shape} /> {word}
    </span>
  );
}
