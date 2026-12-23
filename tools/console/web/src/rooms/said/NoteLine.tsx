// A note in a thread: what happened, then who did it. Every word is the console's own; only the
// name is a member's. Part of rooms/said.
import type { ReactNode } from "react";
import type { RoomMessage } from "../../api/rooms";
import { SaidName } from "./SaidName";
import { authorOf, SaidTime } from "./SaidHead";
import styles from "./said.module.css";

function noteWords(message: RoomMessage): ReactNode {
  const who = message.mine ? "you" : <SaidName who={authorOf(message)} />;
  switch (message.kind) {
    case "compact":
      return <>compacted by {who}</>;
    case "clear":
      return <>room agent cleared, old thread in log/archive/ · by {who}</>;
    case "stop":
      return <>ask stopped by {who}</>;
    case "skip":
      return (
        <>
          went on without an answer: the agent on {message.mine ? "your PC" : <>{who}&apos;s PC</>}
        </>
      );
    case "answer":
      // Never "skipped": they may never have seen the question.
      return message.mine ? "you didn't answer" : <>didn&apos;t answer: {who}</>;
    default:
      return "an entry this version can't show";
  }
}

/** compact, clear, stop, skip, and an answer whose `answers` is null. */
export function NoteLine({ message, now }: { message: RoomMessage; now: number }) {
  return (
    <div className={styles.note} data-hash={message.hash}>
      Note · {noteWords(message)} · <SaidTime message={message} now={now} />
      <span data-end={message.hash} aria-hidden="true" />
    </div>
  );
}
