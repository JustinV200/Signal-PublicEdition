// A run of one author's messages: the head, then each message's words in their own boxes. Yours
// (chat and asks) sit right in a filled box; all else sits left behind a line. Part of
// rooms/said.
import { memo } from "react";
import type { RoomMessage } from "../../api/rooms";
import { formatClock } from "../../time";
import { WarnText } from "../look/WarnText";
import { PlainWords } from "./PlainWords";
import { AnswerWords, QuestionWords } from "./QuestionWords";
import { ReplyWords } from "./ReplyWords";
import { SaidHead } from "./SaidHead";
import { shownAt } from "./shownAt";
import styles from "./said.module.css";
import { saidWhen } from "./words";
import type { FormatBudget } from "./words";

export interface SaidRunProps {
  /** One author and kind, with `about` and `isLate`, as S/thread's rows have them. */
  messages: readonly RoomMessage[];
  about?: RoomMessage | null;
  isLate?: boolean;
  you: string;
  yourLabels: readonly string[];
  now: number;
  /** One per open thread, from `newFormatBudget()`. */
  budget: FormatBudget;
  /** A forked post's one `!` line; nothing sends it yet (contract Amendment 13). */
  warning?: string | null;
}

/** The message's own time, as a tooltip, when its minute differs from the head's. */
function ownTime(message: RoomMessage, first: RoomMessage, now: number): string | undefined {
  const [at, headAt] = [shownAt(message), shownAt(first)];
  return formatClock(at) === formatClock(headAt) ? undefined : saidWhen(at, now);
}

/** The run's messages, each with `data-hash` and the `data-end` mark scrolling and reads need. */
export const SaidRun = memo(function SaidRun(props: SaidRunProps) {
  const { messages, about = null, isLate = false, you, yourLabels, now, budget } = props;
  const first = messages[0];
  if (!first) return null;
  const isMine = first.mine && (first.kind === "chat" || first.kind === "ask");

  const words = (message: RoomMessage) => {
    switch (message.kind) {
      case "reply":
        return <ReplyWords text={message.text} budget={budget} />;
      case "question":
        return <QuestionWords message={message} />;
      case "answer":
        return <AnswerWords message={message} about={about} isLate={isLate} />;
      default:
        return <PlainWords text={message.text} isMine={isMine} yourLabels={yourLabels} />;
    }
  };

  return (
    <div className={isMine ? `${styles.run} ${styles.mine}` : styles.run}>
      <SaidHead message={first} about={about} isLate={isLate} you={you} now={now} />
      {props.warning && (
        <div className={styles.note}>
          <WarnText>{props.warning}</WarnText>
        </div>
      )}
      {messages.map((message) => (
        <div key={message.hash} data-hash={message.hash} title={ownTime(message, first, now)}>
          {words(message)}
          {message.mentionsMe && <div className={styles.note}>@ mentions you</div>}
          <span data-end={message.hash} aria-hidden="true" />
        </div>
      ))}
    </div>
  );
});
