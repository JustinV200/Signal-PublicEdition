// The answer controls of one wait or job question, by what it asks: Yes / No, a button per
// choice (2-4) or a Select with Send (5-6), a text box, a longer text box or a date picker
// with Send, `Mark done`, or plain `Done` for no ask. An ask that takes it adds `Decline to
// answer`. Each button shows `Working…` while its request runs. One component for Home's
// Needs you list and the Job hunt page's questions.
import type { Ask } from "../../api";
import { DECLINE_ANSWER } from "../../api";
import { Button } from "../../ui";
import { ChoiceSelect } from "./ChoiceSelect";
import { TypedAnswer } from "./TypedAnswer";

/** Choices up to this many get a button each; more get a Select. */
const MAX_BUTTON_CHOICES = 4;

export interface AnswerControlsProps {
  /** The wait's ref, for the controls' ids. */
  refName: string;
  /** What the request says; a half-typed answer is kept only while it stays the same. */
  about: string;
  ask: Ask | null;
  /** A request is running: every button reads `Working…`. */
  isPending: boolean;
  /** Sends an answer (`yes`, an option's label, the typed text, `done` or the decline words). */
  onAnswer: (value: string) => void;
  /** Closes the wait with no answer (a wait with no ask). */
  onDone: () => void;
}

/** The controls for the ask's own kind (never the decline button). */
function KindControls({
  refName,
  about,
  ask,
  isPending,
  onAnswer,
}: Omit<AnswerControlsProps, "onDone"> & { ask: Ask }) {
  if (ask.type === "yes_no") {
    return (
      <>
        <Button primary pending={isPending} onClick={() => onAnswer("yes")}>
          Yes
        </Button>
        <Button pending={isPending} onClick={() => onAnswer("no")}>
          No
        </Button>
      </>
    );
  }
  if (ask.type === "done") {
    return (
      <Button primary pending={isPending} onClick={() => onAnswer("done")}>
        Mark done
      </Button>
    );
  }
  if (ask.type === "text" || ask.type === "long_text" || ask.type === "date") {
    const typed = { refName, about, kind: ask.type, isPending, onAnswer };
    return <TypedAnswer {...typed} />;
  }
  if (ask.options.length > MAX_BUTTON_CHOICES) {
    return (
      <ChoiceSelect
        refName={refName}
        options={ask.options}
        isPending={isPending}
        onAnswer={onAnswer}
      />
    );
  }
  return (
    <>
      {ask.options.map((option) => (
        <Button key={option} pending={isPending} onClick={() => onAnswer(option)}>
          {option}
        </Button>
      ))}
    </>
  );
}

/** The controls for `ask` (null: just Done), plus Decline when the ask takes it. */
export function AnswerControls(props: AnswerControlsProps) {
  const { refName, about, ask, isPending, onAnswer, onDone } = props;
  if (!ask) {
    return (
      <Button primary pending={isPending} onClick={onDone}>
        Done
      </Button>
    );
  }
  return (
    <>
      <KindControls {...{ refName, about, ask, isPending, onAnswer }} />
      {ask.canDecline && (
        <Button pending={isPending} onClick={() => onAnswer(DECLINE_ANSWER)}>
          Decline to answer
        </Button>
      )}
    </>
  );
}
