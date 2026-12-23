// The head over a run of messages: the console's own words, the person (key first) and the time.
// Also SaidTime, the one place a message's time is drawn. Part of rooms/said.
import { useState } from "react";
import type { ReactNode } from "react";
import type { NamedKey, RoomMessage } from "../../api/rooms";
import { SaidName } from "./SaidName";
import { shownAt } from "./shownAt";
import styles from "./said.module.css";
import { saidWhen } from "./words";

const CLOCKS_DIFFER =
  "The sender's clock and this PC's don't match. This is about when this PC got the message.";

/** A message's time, with `Clocks differ` when this PC placed it itself. */
export function SaidTime({ message, now }: { message: RoomMessage; now: number }) {
  const [isExplained, setExplained] = useState(false);
  return (
    <>
      {saidWhen(shownAt(message), now)}
      {message.placedAt !== null && (
        <>
          {" "}
          <button
            type="button"
            className={styles.clocks}
            aria-expanded={isExplained}
            onClick={() => setExplained(!isExplained)}
          >
            Clocks differ
          </button>
          {isExplained && <span className={styles.explained}>{CLOCKS_DIFFER}</span>}
        </>
      )}
    </>
  );
}

/** Who wrote `message`, as `SaidName` takes them. */
export function authorOf(message: RoomMessage): NamedKey {
  const { author, authorName, keyShort, keyFull } = message;
  return { key: author, name: authorName, keyShort, keyFull };
}

export interface SaidHeadProps {
  /** The run's first message. */
  message: RoomMessage;
  about: RoomMessage | null;
  isLate: boolean;
  you: string;
  now: number;
}

/** The head's lines; the time ends the last one. */
function headLines(props: SaidHeadProps): ReactNode[] {
  const { message, about, isLate, you, now } = props;
  const time = <SaidTime message={message} now={now} />;
  const author = <SaidName who={authorOf(message)} />;
  // The daemon checks that a reply or question is signed by the member whose PC ran it.
  const pc = message.author === you ? "your PC" : <>{author}&apos;s PC</>;
  switch (message.kind) {
    case "ask":
      return [
        <>
          Asked by {message.mine ? "you" : author} · {time}
        </>,
      ];
    case "reply":
      return [
        <>Room agent · on {pc}</>,
        <>
          {askerWords(message.asker, you)} · {time}
        </>,
      ];
    case "question": {
      const asker = message.asker ?? (about && authorOf(about));
      return [
        <>Question from the room agent · on {pc}</>,
        <>
          {forWords(asker, you)} · {time}
        </>,
      ];
    }
    case "request":
      return [
        <>
          Request to another member&apos;s PC, from the agent of {author} · {time}
        </>,
      ];
    case "help":
      return [
        <>
          Answer to a request, from the PC of {author} · {time}
        </>,
      ];
    case "answer":
      return [
        <>
          {answerWords(message, isLate && about !== null, author)} · {time}
        </>,
      ];
    default:
      return [
        <>
          {message.mine ? "You" : author} · {time}
        </>,
      ];
  }
}

function askerWords(asker: NamedKey | null, you: string): ReactNode {
  if (!asker) return "asker unknown";
  if (asker.key === you) return "asked by you";
  return (
    <>
      asked by <SaidName who={asker} />
    </>
  );
}

function forWords(asker: NamedKey | null, you: string): ReactNode {
  if (!asker) return "for the person who asked";
  if (asker.key === you) return "for you";
  return (
    <>
      for <SaidName who={asker} />
    </>
  );
}

function answerWords(message: RoomMessage, isLate: boolean, author: ReactNode): ReactNode {
  if (message.mine) return isLate ? "You answered too late" : "Your answer";
  return (
    <>
      {isLate ? "Answered too late by" : "Answer from"} {author}
    </>
  );
}

/** Each line is its own block, so one person's name can never stand before another's line. */
export function SaidHead(props: SaidHeadProps) {
  return (
    <header className={styles.head}>
      {headLines(props).map((line, i) => (
        <div key={i}>{line}</div>
      ))}
    </header>
  );
}
