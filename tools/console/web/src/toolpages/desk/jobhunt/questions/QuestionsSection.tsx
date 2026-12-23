// The Job hunt page's `Needs your answer` section: one card per open needs-info question, the
// line saying which applications retry on the next run (with `Retry now`), the result of the last
// answer or skip, and a note for older rows with no question listed. It reads its own data and
// shows nothing at all when there is nothing to answer. An edition without the questions CLI
// shows its words only; a failed read shows the error with Check again.
import { useEffect } from "react";
import { keepOnly } from "../../../../kept";
import { Button, Mark } from "../../../../ui";
import { ResultLine } from "../../../../needsyou";
import type { ListState } from "../../../frame";
import desk from "../../desk.module.css";
import { runButton } from "../jobhuntWords";
import type { JobhuntView } from "../parse";
import { useRunNow } from "../useRunNow";
import { QuestionCard } from "./QuestionCard";
import type { QuestionsView } from "./parseQuestions";
import { headWords, retryWords, unregisteredWords } from "./questionsWords";
import styles from "./questions.module.css";
import { useQuestions } from "./useQuestions";

const HEAD_SUB =
  "Answers go into profile.md (Application answers). Applications that were waiting on them retry on the next run.";
const noop = () => {};

/** The retry line and its `Retry now` button (the page's own run start). */
function RetryLine({
  view,
  run,
  page,
}: {
  view: QuestionsView;
  run: JobhuntView;
  page: ListState;
}) {
  const now = useRunNow(page);
  const words = retryWords(view);
  if (!words) return null;
  const button = runButton(run);
  const reason = button.kind === "run" ? button.disabledReason : "a run is going";
  return (
    <div>
      <p className={styles.retry}>
        <Mark shape="check" /> {words}{" "}
        <Button pending={now.isStarting} disabledReason={reason} onClick={() => void now.start()}>
          Retry now
        </Button>
      </p>
      {now.failure && <p className={desk.errorWords}>{now.failure}</p>}
    </div>
  );
}

/** The section, or nothing when there is nothing to answer. */
export function QuestionsSection({ view, state }: { view: JobhuntView; state: ListState }) {
  const q = useQuestions();
  // A half-typed answer to a question that is answered or gone is dropped.
  useEffect(() => {
    if (!q.read?.available) return;
    keepOnly(
      "answer:jh-",
      q.read.view.questions.map((question) => question.id),
    );
  }, [q.read]);
  if (q.error && !q.read) {
    return (
      <p className={desk.errorWords} role="alert">
        <Mark shape="cross" /> Couldn't read the job questions: {q.error}{" "}
        <Button onClick={q.reload}>Check again</Button>
      </p>
    );
  }
  if (!q.read) return null;
  if (!q.read.available) return <p className={desk.quiet}>{q.read.words}</p>;
  const { view: data } = q.read;
  const older = unregisteredWords(data.unregistered);
  const isEmpty = data.questions.length === 0 && data.retry.length === 0 && !older;
  if (isEmpty && !q.result) return null;
  return (
    <section className={desk.block} aria-label="Job form questions">
      {data.questions.length > 0 && (
        <>
          <h3 className={desk.subhead}>
            <Mark shape="diamond" /> {headWords(data)}
          </h3>
          <p className={desk.quiet}>{HEAD_SUB}</p>
        </>
      )}
      <ResultLine result={q.result} isPending={false} onUndo={noop} />
      <RetryLine view={data} run={view} page={state} />
      {data.questions.length > 0 && (
        <ul className={styles.cards}>
          {data.questions.map((question) => (
            <QuestionCard
              key={question.id}
              question={question}
              onAnswer={q.answer}
              onSkip={q.skip}
              onReload={q.reload}
            />
          ))}
        </ul>
      )}
      {older && <p className={desk.quiet}>{older}</p>}
      {q.error && (
        <p className={desk.errorWords} role="alert">
          <Mark shape="cross" /> Couldn't read the job questions again: {q.error}{" "}
          <Button onClick={q.reload}>Check again</Button>
        </p>
      )}
    </section>
  );
}
