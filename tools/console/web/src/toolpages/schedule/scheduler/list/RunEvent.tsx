// What fired a run (ds7 4): the event's title after the reason, and, when it carried one, its
// payload in a native `<details>` as plain text. Everything from an event is a text node in a
// `<pre>`, never HTML (a mail's subject can hold any markup).
import type { RunEvent as RunEventData } from "../../../../api/scheduler";
import { CUT_WORDS, payloadText } from "../data/payloadText";
import styles from "./history.module.css";

/** The title, then the payload's `What the event carried` disclosure. */
export function RunEvent({ event }: { event: RunEventData }) {
  return (
    <>
      <span className={styles.was}>· {event.title}</span>
      {event.payload !== null && (
        <details className={styles.payload}>
          <summary>What the event carried</summary>
          <pre>{payloadText(event.payload)}</pre>
          {event.isCut && <p className={styles.was}>{CUT_WORDS}</p>}
        </details>
      )}
    </>
  );
}
