// A code block of the review: one numbered block per real line, so a wrapped part can't pass
// for a line of its own. It draws what it is given (see codeText.ts) and never reads the text
// itself. What is left out is said in words under the block, never inside the numbered text.
import { memo } from "react";
import { Button } from "../../../ui";
import type { Drawn } from "./codeText";
import styles from "../review.module.css";

const count = (value: number) => value.toLocaleString("en-US");

interface CodeLinesProps {
  drawn: Drawn;
  /** Draws the next step. */
  onMore: () => void;
}

/**
 * The lines drawn so far, and what is left of them. Memoised: a click on one file must not
 * redraw every other file's lines, so `onMore` has to stay the same function.
 */
export const CodeLines = memo(function CodeLines({ drawn, onMore }: CodeLinesProps) {
  return (
    <>
      <pre className={styles.code}>
        {drawn.lines.map((line, index) => (
          <span key={index} className={styles.line} data-line="">
            {line}
          </span>
        ))}
      </pre>
      {drawn.more && (
        <div className={styles.fileButtons}>
          {drawn.lineLeft > 0 && (
            <span className={styles.change}>
              line {count(drawn.lines.length)} goes on: {count(drawn.lineLeft)} more character
              {drawn.lineLeft === 1 ? "" : "s"}
            </span>
          )}
          {drawn.lines.length < drawn.total && (
            <span className={styles.size}>
              {count(drawn.lines.length)} of {count(drawn.total)} lines shown.
            </span>
          )}
          <Button onClick={onMore}>{drawn.more}</Button>
        </div>
      )}
    </>
  );
});
