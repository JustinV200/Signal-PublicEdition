// A room agent's question and the asker's answer, read only: nothing here can be pressed to
// answer. Each of their strings is its own box; the console's words stand between the boxes.
// Part of rooms/said.
import type { AskedQuestion, RoomMessage } from "../../api/rooms";
import { PlainWords, Unshown } from "./PlainWords";
import styles from "./said.module.css";

/** `Question 1 of 2 · pick any number`, each half only when it says something. */
function countWords(index: number, total: number, isMulti: boolean): string {
  const place = total > 1 ? `Question ${index + 1} of ${total}` : "";
  return [place, isMulti ? "pick any number" : ""].filter(Boolean).join(" · ");
}

function Asked({ asked, words }: { asked: AskedQuestion; words: string }) {
  const { header, question, options, recommended } = asked;
  return (
    <>
      {words && <div className={styles.note}>{words}</div>}
      <PlainWords text={header ? `${header}\n${question}` : question} />
      <ul className={styles.options}>
        {options.map((option, i) => (
          <li key={i}>
            <PlainWords lead={option.label} text={option.description} />
            {option.label === recommended && (
              <div className={styles.note}>the agent&apos;s pick</div>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

/** The questions of a `question` message. */
export function QuestionWords({ message }: { message: RoomMessage }) {
  const questions = message.questions ?? [];
  if (questions.length === 0) return <Unshown />;
  return (
    <>
      {questions.map((asked, i) => (
        <Asked key={i} asked={asked} words={countWords(i, questions.length, asked.multi)} />
      ))}
    </>
  );
}

export interface AnswerWordsProps {
  message: RoomMessage;
  /** The question it answers, or null when this PC doesn't hold it. */
  about: RoomMessage | null;
  isLate: boolean;
}

/** The answers of an `answer` message, by question number. */
export function AnswerWords({ message, about, isLate }: AnswerWordsProps) {
  const answers = Object.entries(message.answers ?? {}).sort(([a], [b]) => Number(a) - Number(b));
  return (
    <>
      {answers.length === 0 && <Unshown />}
      {answers.map(([number, text]) => (
        <div key={number}>
          {(answers.length > 1 || number !== "1") && (
            // The number is a key of the sender's object: digits only, or none.
            <div className={styles.note}>To question {Number(number) || "?"}</div>
          )}
          <PlainWords text={text} />
        </div>
      ))}
      {!about && (
        <div className={styles.note}>The question is further up. Press Show earlier to see it.</div>
      )}
      {about && isLate && (
        <div className={styles.note}>The agent had already gone on without it.</div>
      )}
    </>
  );
}
