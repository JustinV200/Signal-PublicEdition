// One line of plain words saying why a part of the form can't change here. No icon and no colour:
// the words carry the meaning (the console is read by a colourblind owner).
import styles from "../form.module.css";

/** `words` as a quiet line; `id` lets a control point at it with `aria-describedby`. */
export function LockedNote({ id, words }: { id: string; words: string }) {
  return (
    <p id={id} className={styles.locked}>
      {words}
    </p>
  );
}
