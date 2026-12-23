// The typed answers of a wait or a job question: a one-line text box, a longer text box (Enter
// sends, Shift+Enter adds a line) or a date picker, each with a Send button. Part of the one
// shared AnswerControls (Home's Needs you list and the Job hunt page both use it). A half-typed
// answer is kept across page changes (kept/).
import { useKept } from "../../kept";
import { Button } from "../../ui";
import styles from "../needsyou.module.css";

/** The server's cap on a one-line answer (MAX_ANSWER_CHARS). */
const MAX_TEXT_CHARS = 500;
/** The server's cap on a longer answer (MAX_LONG_ANSWER_CHARS). */
const MAX_LONG_CHARS = 1000;
const LONG_ROWS = 3;

export interface TypedAnswerProps {
  refName: string;
  /** What the request says: an answer typed for other words isn't shown. */
  about: string;
  kind: "text" | "long_text" | "date";
  isPending: boolean;
  onAnswer: (value: string) => void;
}

/** The label, box and Send for `kind`. Blank answers aren't sent. */
export function TypedAnswer({ refName, about, kind, isPending, onAnswer }: TypedAnswerProps) {
  const [text, setText] = useKept(`answer:${refName}`, `${kind} ${about}`, () => "");
  const answer = text.trim();
  const id = `needs-${refName}-${kind === "long_text" ? "long" : kind}`;
  const send = () => {
    if (answer) onAnswer(answer);
  };
  // Enter sends; in the longer box Shift+Enter is left alone so it adds a line.
  const onKeyDown = (event: { key: string; shiftKey: boolean; preventDefault: () => void }) => {
    if (event.key !== "Enter" || (kind === "long_text" && event.shiftKey)) return;
    event.preventDefault();
    send();
  };
  return (
    <>
      <label htmlFor={id}>{kind === "date" ? "Your date" : "Your answer"}</label>
      {kind === "long_text" ? (
        <span className={styles.longBox}>
          <textarea
            id={id}
            className={styles.text}
            rows={LONG_ROWS}
            value={text}
            maxLength={MAX_LONG_CHARS}
            aria-describedby={`${id}-hint`}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={onKeyDown}
          />
          <span id={`${id}-hint`} className={styles.hint}>
            Enter sends · Shift+Enter for a new line
          </span>
        </span>
      ) : (
        <input
          id={id}
          type={kind === "date" ? "date" : "text"}
          className={styles.text}
          value={text}
          maxLength={kind === "text" ? MAX_TEXT_CHARS : undefined}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
        />
      )}
      <Button
        primary
        pending={isPending}
        awaitsInput={!answer}
        quietReason={
          answer ? undefined : kind === "date" ? "Pick a date first" : "Type an answer first"
        }
        onClick={send}
      >
        <>
          Send<span className="sr-only"> answer to {refName}</span>
        </>
      </Button>
    </>
  );
}
