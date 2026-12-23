// The hidden question's strip (ds2 6.1): says how many questions wait and who
// asked, with Show to bring the dialog back.
import { useStore } from "../state";
import { Button } from "../ui";
import styles from "./questions.module.css";
import { stripWords } from "./words";

interface QuestionStripProps {
  /** The first question: the one Show opens. */
  questionId: string;
  count: number;
  /** The first question's asker (named on the desk, not on the phone). */
  askerName: string;
  /** The first question is a room's. */
  isRoom: boolean;
  isPhone: boolean;
}

/** `? 1 question from Job applications waits · Show`. */
export function QuestionStrip(props: QuestionStripProps) {
  const { questionId, count, askerName, isRoom, isPhone } = props;
  const { dispatch } = useStore();
  return (
    <div className={isPhone ? styles.stripPhone : styles.strip}>
      <span aria-hidden="true" className={styles.mark}>
        ?
      </span>
      <span>{stripWords(count, askerName, isPhone, isRoom)}</span>
      {/* A room's words wrap at phone width, which would strand the dot. */}
      {!(isPhone && isRoom) && <span aria-hidden="true">·</span>}
      <span className={styles.show}>
        <Button
          expanded={false}
          onClick={() => dispatch({ type: "questionsHidden", isHidden: false, id: questionId })}
        >
          Show
        </Button>
      </span>
    </div>
  );
}
