// The question dialog (ds2 6.1): a non-modal <dialog> showing one ask's
// questions. Picks survive Hide and Show (it stays mounted; only its `open`
// attribute changes) and a change of page (kept/). It takes no focus on mounting:
// typing is never stolen. All agent text is plain text. A room's question also says
// what an answer is (RoomNotice), spells out hidden characters and sends only by
// the button.
import { useId } from "react";
import { cardNote } from "../../agents";
import type { Question } from "../../api";
import { focusInput } from "../../input";
import { useKept } from "../../kept";
import { findAgent, useStore } from "../../state";
import {
  answerButtonLabel,
  answersToSend,
  enterPick,
  hasRepeatedText,
  startingPicks,
} from "../picks";
import type { Pick } from "../picks";
import { timeLeftWords } from "../words";
import styles from "./dialog.module.css";
import { QuestionButtons } from "./QuestionButtons";
import { questionKeyHandler } from "./questionKeyHandler";
import { QuestionFieldset } from "./QuestionFieldset";
import { QuestionHeader } from "./QuestionHeader";
import { RoomNotice } from "./RoomNotice";
import { useAnswer } from "./useAnswer";

const REPEATED_WORDS = "two questions read the same, so this can only be skipped";

interface QuestionDialogProps {
  question: Question;
  /** How many questions wait in all (the header's `1 of N` when over 1). */
  total: number;
  /** False while collapsed to the strip: the dialog stays mounted so picks survive. */
  isOpen: boolean;
  /** This page's answer came back stale: the alert and Close replace Answer and Skip. */
  isStale: boolean;
  /** True just after it took another question's place: clicks and keys are ignored. */
  isGuarded?: () => boolean;
  isPhone: boolean;
  /** In Home's pinned stack: full card width, not its own scroller. */
  isInline?: boolean;
  /** Epoch ms, for the time left. */
  now: number;
  agentName: string;
  onShowAgent: () => void;
}

/** The dialog for one waiting question; the dock opens the first. */
export function QuestionDialog(props: QuestionDialogProps) {
  const { question, total, isOpen, isStale, isPhone, isInline, now, agentName, onShowAgent } =
    props;
  const { state, dispatch } = useStore();
  const titleId = useId();
  const noticeId = useId();
  const { room } = question;
  const [picks, setPicks] = useKept<readonly Pick[]>(
    `picks:${question.id}`,
    JSON.stringify(question.questions),
    () => startingPicks(question.questions, room !== null),
  );
  const answer = useAnswer(question.id);
  const isGuarded = () => props.isGuarded?.() ?? false;

  // Hide and Esc never skip: the ask stays, collapsed to the strip, and typing goes on.
  const hide = () => {
    dispatch({ type: "questionsHidden", isHidden: true });
    focusInput();
  };
  // One Answer sends every question's answer; nothing goes until each has one.
  const sendIfComplete = (next: readonly Pick[]) => {
    const answers = answersToSend(question.questions, next, room !== null);
    if (answers && !isGuarded()) answer.send(answers);
  };
  const change = (index: number, pick: Pick) => {
    if (!isGuarded()) setPicks(picks.map((current, i) => (i === index ? pick : current)));
  };
  // Enter on an option picks it (unless it already is); an own question is answered when
  // that completes the ask, a room's only by the button.
  // The tests here have no DOM, so this wiring of the room rule (`enterPick`, `isSend`,
  // `answersToSend` above) is covered only by a browser check.
  const enter = (index: number, option: number | "other" | null) => {
    if (isGuarded()) return;
    const asked = question.questions[index];
    const { pick, isSend } = enterPick(picks[index], asked, option, room !== null);
    const next = picks.map((current, i) => (i === index ? pick : current));
    setPicks(next);
    if (isSend) sendIfComplete(next);
  };
  const onKeyDown = questionKeyHandler({
    onHide: hide,
    onEnterOption: enter,
    onEnterOther: (index) => enter(index, null),
  });

  const isUnanswerable = room !== null && hasRepeatedText(question.questions);

  return (
    <dialog
      open={isOpen}
      aria-labelledby={titleId}
      aria-describedby={room ? noticeId : undefined}
      className={[styles.dialog, isPhone && styles.phone, isInline && styles.inline, "anim-pop"]
        .filter(Boolean)
        .join(" ")}
      onKeyDown={onKeyDown}
    >
      <QuestionHeader
        titleId={titleId}
        agentName={agentName}
        total={total}
        // A room's agent isn't one on this PC, so there is nothing to open.
        onShowAgent={room ? undefined : onShowAgent}
        onHide={hide}
      />
      {room && <RoomNotice id={noticeId} room={room} asker={question.asker} />}
      {question.questions.map((asked, index) => (
        <QuestionFieldset
          key={asked.question}
          asked={asked}
          questionIndex={index}
          isFromRoom={room !== null}
          pick={picks[index]}
          onChange={(pick) => change(index, pick)}
        />
      ))}
      <QuestionButtons
        // A room's question already has its own notice above.
        note={room ? null : cardNote(findAgent(state.agents.tree, question.agent))}
        label={isUnanswerable ? null : answerButtonLabel(question.questions, picks)}
        blockedReason={isUnanswerable ? REPEATED_WORDS : undefined}
        isStale={isStale}
        isPending={answer.isPending}
        error={answer.error}
        timeLeft={timeLeftWords(question.at, now)}
        isRoom={room !== null}
        onAnswer={() => sendIfComplete(picks)}
        onSkip={() => {
          if (!isGuarded()) answer.send(null);
        }}
        onClose={() => {
          dispatch({ type: "questionClosed", id: question.id });
          focusInput();
        }}
      />
    </dialog>
  );
}
