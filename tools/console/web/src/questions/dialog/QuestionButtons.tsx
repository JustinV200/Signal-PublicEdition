// The dialog's foot: Answer (naming what it will send, for own questions) and Skip with the time
// left, or after a stale answer the alert and Close; a failed send says why.
// The foot sticks to the dialog's bottom, so Answer shows however short the window is. Except on
// Home under 860px with the room mark's note in it: there it scrolls with the question.
// A room agent's question draws only the console's own words here: `Answer the room`,
// and fixed words for a failure.
import { CardMarkNote } from "../../agents";
import { Button, Mark } from "../../ui";
import styles from "./dialog.module.css";

const PICK_HINT = "pick an option or type one";
const SKIP_TITLE = "Tells the agent you skipped it; it carries on with its own default";
const TIME_LEFT_TITLE =
  "Not answered by then, it's skipped: the agent carries on with its own default";
const ROOM_ANSWER = "Answer the room";
const ROOM_FAILED = "Not answered. Try again, or Skip.";
const STALE_WORDS = "This question already ended, so the answer wasn't used.";

interface QuestionButtonsProps {
  /** The asker's room mark in words (`cardNote`), kept in the foot so it shows with Answer. */
  note?: string | null;
  /** The words after `Answer:`; null while a question has no answer yet. */
  label: string | null;
  /** Why Answer is off whatever is picked, said after it. */
  blockedReason?: string;
  isStale: boolean;
  isPending: boolean;
  /** Why the last send failed (a refusal, the daemon down); null otherwise. */
  error: string | null;
  timeLeft: string;
  /** A room agent's question. */
  isRoom: boolean;
  onAnswer: () => void;
  onSkip: () => void;
  /** Close after a stale answer: the question leaves this page. */
  onClose: () => void;
}

/** Answer / Skip / time left (or the stale alert and Close), then any failure's words. */
export function QuestionButtons(props: QuestionButtonsProps) {
  const { label, isStale, isPending, error, timeLeft, isRoom, onAnswer, onSkip, onClose } = props;
  const own = label ? `Answer: ${label}` : "Answer";
  return (
    <div className={props.note ? `${styles.foot} ${styles.noted}` : styles.foot}>
      <CardMarkNote note={props.note} />
      <div className={styles.buttons}>
        {isStale ? (
          <Button onClick={onClose}>Close</Button>
        ) : (
          <>
            <Button
              primary
              awaitsInput={!label}
              disabledReason={props.blockedReason}
              quietReason={label ? undefined : PICK_HINT}
              pending={isPending}
              onClick={onAnswer}
            >
              {isRoom ? ROOM_ANSWER : own}
            </Button>
            <span title={SKIP_TITLE}>
              <Button pending={isPending} onClick={onSkip}>
                Skip
              </Button>
            </span>
          </>
        )}
        <span className={styles.timeLeft} title={TIME_LEFT_TITLE}>
          {timeLeft}
        </span>
      </div>
      {isStale && (
        <p role="alert" className={styles.stale}>
          {STALE_WORDS}
        </p>
      )}
      {error && (
        <p role="alert" className={styles.error}>
          <Mark shape="cross" /> {isRoom ? ROOM_FAILED : `Not answered: ${error}`}
        </p>
      )}
    </div>
  );
}
