// Home's NEEDS YOU list: every question an agent asked (marked `?`, with the
// time left and a Show button that opens the sheet), then every task waiting on
// the owner, marked `!`, with what the orchestrator needs from them and a Reply
// button that opens Chat with `Re "<task name>": ` typed in.
import { askerName, questionNeedWords } from "../../questions";
import { openQuestions, useStore } from "../../state";
import { useTicker } from "../../time";
import { Button } from "../../ui";
import { ReplyButton } from "../nav";
import styles from "./home.module.css";

const NOTHING = "Nothing needs you right now.";
const NOT_KNOWN = "No task list from Claude yet.";
/** How often a question's time left is re-read. */
const NEED_TICK_MS = 15_000;

/** The list, or a line saying there is nothing in it. */
export function NeedsYouList() {
  const { state, dispatch } = useStore();
  const { tasks } = state;
  const now = useTicker(NEED_TICK_MS);
  const asked = openQuestions(state.questions, now);
  const waiting = tasks?.active.filter((task) => task.status === "needs_you") ?? [];
  const count = asked.length + waiting.length;
  return (
    <section className={styles.section} aria-label="Needs you">
      <div className="hud-label">{`Needs you · ${count}`}</div>
      {count === 0 ? (
        <p className={styles.quiet}>{tasks ? NOTHING : NOT_KNOWN}</p>
      ) : (
        <ul className={styles.needs}>
          {asked.map((question) => (
            <li key={question.id} className={styles.need}>
              <span className={styles.needName}>
                ? {questionNeedWords(askerName(state.agents.tree, question), question.at, now)}
              </span>
              <Button
                onClick={() =>
                  dispatch({ type: "questionsHidden", isHidden: false, id: question.id })
                }
              >
                Show
              </Button>
            </li>
          ))}
          {waiting.map((task) => (
            <li key={task.id} className={styles.need}>
              <span className={styles.needName}>! {task.name}</span>
              {task.you && <span className={styles.needYou}>{task.you}</span>}
              <ReplyButton taskName={task.name} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
