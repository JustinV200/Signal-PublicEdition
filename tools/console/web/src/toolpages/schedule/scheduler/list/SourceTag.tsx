// A row's label column: the source's mark (clock, bubble, hexagon, grid; always `--fg-2`, never a
// state colour) and its word in 600. The word carries the source; the mark only repeats it.
import { Mark } from "../../../../ui";
import type { MarkShape } from "../../../../ui";
import styles from "./list.module.css";

/** `◷ Scheduler`, `▭ M2 wave 0`... */
export function SourceTag({ shape, word }: { shape: MarkShape; word: string }) {
  return (
    <span className={styles.src} title={word}>
      <Mark shape={shape} />
      {word}
    </span>
  );
}
