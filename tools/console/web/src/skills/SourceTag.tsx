// The bordered tag that says where a skill lives (`■ Signal`, `● Yours`,
// `◆ Plugin: x`). The word carries the meaning; the mark is a second cue.
import { Mark } from "../ui";
import type { SourceLook } from "./sourceLook";
import styles from "./sourceTag.module.css";

/** One source tag. */
export function SourceTag({ look }: { look: SourceLook }) {
  return (
    <span className={styles.tag}>
      <Mark shape={look.shape} />
      {look.word}
    </span>
  );
}
