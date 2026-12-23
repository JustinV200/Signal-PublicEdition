// Who has read up to a message. Names on the line up to three; from four, a count that holds them.
import { Fragment, useState } from "react";
import type { NamedKey } from "../../../api/rooms";
import { SaidName } from "../../said";
import styles from "../thread.module.css";
import { personWords } from "./personWords";

/** From this many readers the names go into a box. */
const COUNT_FROM = 4;

/**
 * `Seen by 2: …`, `Seen by 5` or `Seen by everyone`. Only `isEveryone` says `everyone`, with no
 * number and no colon, so a member named `everyone` can't be taken for it.
 */
export function SeenLine({
  readers,
  isEveryone,
}: {
  readers: readonly NamedKey[];
  isEveryone: boolean;
}) {
  const [isOpen, setIsOpen] = useState(false);
  if (isEveryone) return <p className={styles.seen}>Seen by everyone</p>;
  if (readers.length < COUNT_FROM) {
    return (
      <p className={styles.seen}>
        Seen by {readers.length}:{" "}
        {readers.map((who, at) => (
          <Fragment key={who.key}>
            {at > 0 && ", "}
            <SaidName who={who} />
          </Fragment>
        ))}
      </p>
    );
  }
  return (
    <div className={styles.seen}>
      <button
        type="button"
        className={styles.seenCount}
        aria-expanded={isOpen}
        // It only opens a popover, so the log goes on following (scroll/measureRows).
        aria-haspopup="true"
        aria-label={`Seen by ${readers.length}: ${readers.map(personWords).join(", ")}`}
        onClick={() => setIsOpen(!isOpen)}
      >
        Seen by {readers.length}
      </button>
      <ul className={styles.seenList}>
        {readers.map((who) => (
          <li key={who.key}>
            <SaidName who={who} />
          </li>
        ))}
      </ul>
    </div>
  );
}
