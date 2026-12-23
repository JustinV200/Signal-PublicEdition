// One needs-info question on the Job hunt page: who asked (each application with its own
// `Skip this application`), the question as quoted outside text, what the form listed, the
// shared answer controls (with `Decline to answer`) and, on a refusal or a clash with profile.md,
// its words. Company, title, question and options come from job sites: text nodes only.
import { useState } from "react";
import { AnswerControls } from "../../../../needsyou";
import { Button, ConfirmInPlace, Mark } from "../../../../ui";
import { ConflictDiff } from "./ConflictDiff";
import type { AppRef, JobQuestion } from "./parseQuestions";
import { appLabel, askedByWords } from "./questionsWords";
import styles from "./questions.module.css";
import type { WriteOutcome } from "./useQuestions";

/** Applications listed before `Show N more`. */
const FIRST_ASKED = 3;
const OUTSIDE_TIP = "its text came from a job site";

export interface QuestionCardProps {
  question: JobQuestion;
  onAnswer: (id: string, value: string, replace: boolean) => Promise<WriteOutcome>;
  onSkip: (app: AppRef) => Promise<WriteOutcome>;
  /** Re-reads the questions (after the owner keeps profile.md's old answer). */
  onReload: () => void;
}

interface Clash {
  old: string;
  next: string;
  value: string;
}

/** The card for `question` (an `<li>`). */
export function QuestionCard({ question, onAnswer, onSkip, onReload }: QuestionCardProps) {
  const [shown, setShown] = useState(FIRST_ASKED);
  const [skipping, setSkipping] = useState<string | null>(null);
  const [isPending, setIsPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [clash, setClash] = useState<Clash | null>(null);
  const asked = askedByWords(question.asked, shown);

  /** Runs one write; its outcome sets the card's own error or clash. */
  const settle = async (run: () => Promise<WriteOutcome>, value = "") => {
    setIsPending(true);
    setError(null);
    const outcome = await run();
    setIsPending(false);
    setClash(outcome.kind === "conflict" ? { old: outcome.old, next: outcome.next, value } : null);
    if (outcome.kind === "error") setError(outcome.words);
  };
  const send = (value: string, replace = false) =>
    settle(() => onAnswer(question.id, value, replace), value);

  return (
    <li className={styles.card}>
      <p className={styles.askedHead}>{asked.head}</p>
      <ul className={styles.askedList}>
        {asked.visible.map((app) => (
          <li key={app.url} className={styles.askedRow}>
            <span className={styles.who}>{appLabel(app)}</span>
            {skipping === app.url ? (
              <ConfirmInPlace
                question={`Skip ${app.company}? Runs won't retry it.`}
                onYes={async () => {
                  await settle(() => onSkip(app));
                  setSkipping(null);
                }}
                onNo={() => setSkipping(null)}
              />
            ) : (
              <Button onClick={() => setSkipping(app.url)}>
                <>
                  Skip this application<span className="sr-only">: {appLabel(app)}</span>
                </>
              </Button>
            )}
          </li>
        ))}
      </ul>
      {asked.moreWords && (
        <Button onClick={() => setShown(question.asked.length)}>{asked.moreWords}</Button>
      )}
      <blockquote className={styles.quote}>{question.text}</blockquote>
      <p className={styles.tagLine}>
        <span className={styles.outside} title={OUTSIDE_TIP}>
          outside text · from the job form
        </span>
      </p>
      {question.kind === "text" && question.formOptions.length > 0 && (
        <p className={styles.options}>The form listed: {question.formOptions.join("; ")}</p>
      )}
      <div className={styles.controls}>
        <AnswerControls
          refName={`jh-${question.id}`}
          about={question.text}
          ask={{ type: question.kind, options: question.options, canDecline: true }}
          isPending={isPending}
          onAnswer={(value) => void send(value)}
          onDone={() => {}}
        />
      </div>
      {error && (
        <p role="alert" className={styles.error}>
          <Mark shape="cross" /> Not saved: {error}
        </p>
      )}
      {clash && (
        <ConflictDiff
          old={clash.old}
          next={clash.next}
          isPending={isPending}
          onReplace={() => void send(clash.value, true)}
          onKeep={() => {
            setClash(null);
            onReload();
          }}
        />
      )}
    </li>
  );
}
