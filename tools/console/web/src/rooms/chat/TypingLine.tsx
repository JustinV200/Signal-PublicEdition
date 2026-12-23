// The line between the chat log and the composer. One row high whether or not anyone types, so
// nothing under it jumps. Part of rooms/chat.
import { Fragment } from "react";
import { SaidName } from "../said";
import styles from "./chat.module.css";
import { NAMED_MAX, typingCount } from "./typingWords";
import type { Typing } from "./watchTyping";

/** Three dots pulsing in turn; still under reduced motion. */
function Dots() {
  return (
    <span className={styles.dots}>
      <span className="anim-pulse">.</span>
      <span className="anim-pulse">.</span>
      <span className="anim-pulse">.</span>
    </span>
  );
}

export function TypingLine({ typing: { people, said } }: { typing: Typing }) {
  const count = people.length;
  return (
    <div className={styles.typing}>
      {count > 0 && (
        <span className={styles.line} aria-hidden="true">
          <span>{typingCount(count)}</span>
          {count <= NAMED_MAX && (
            // Two names don't fit a narrow row, where the count stands alone.
            <span className={count > 1 ? `${styles.names} ${styles.pair}` : styles.names}>
              {":\u00a0"}
              {people.map((who, at) => (
                <Fragment key={who.key}>
                  {at > 0 && ",\u00a0"}
                  <span className={styles.person}>
                    <SaidName who={who} />
                  </span>
                </Fragment>
              ))}
            </span>
          )}
          <Dots />
        </span>
      )}
      <span className="sr-only" role="status">
        {said}
      </span>
    </div>
  );
}
