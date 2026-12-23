// The questions slice's transitions: the `question` and `question_resolved`
// events, and the dialog's own actions. reducer.ts calls these.
import type { Note, QuestionEvent } from "../../api";
import { resolvedNoteText } from "./noteWords";
import type { QuestionAction, QuestionsState } from "./types";

export const initialQuestions: QuestionsState = {
  waiting: [],
  sendingIds: [],
  staleIds: [],
  isHidden: false,
  shownIds: [],
};

/** `questions` without `id`: the queue and its marks, hidden again once the queue is empty. */
function withoutQuestion(questions: QuestionsState, id: string): QuestionsState {
  const waiting = questions.waiting.filter((question) => question.id !== id);
  return {
    waiting,
    sendingIds: questions.sendingIds.filter((other) => other !== id),
    staleIds: questions.staleIds.filter((other) => other !== id),
    shownIds: questions.shownIds.filter((other) => other !== id),
    isHidden: waiting.length === 0 ? false : questions.isHidden,
  };
}

/**
 * Applies a `question` or `question_resolved` event. A question already waiting (the
 * replay on every connect) changes nothing. Resolved: the question leaves, and `note`
 * says why unless this page answered it (or already told the owner it had ended).
 */
export function reduceQuestionEvent(
  questions: QuestionsState,
  event: QuestionEvent,
  now: number,
): { questions: QuestionsState; note: Note | null } {
  if (event.type === "question") {
    const isKnown = questions.waiting.some((question) => question.id === event.data.id);
    if (isKnown) return { questions, note: null };
    return { questions: { ...questions, waiting: [...questions.waiting, event.data] }, note: null };
  }
  const { questionId, outcome } = event.data;
  const question = questions.waiting.find((other) => other.id === questionId);
  if (!question) return { questions, note: null };
  const isOurs =
    questions.sendingIds.includes(questionId) || questions.staleIds.includes(questionId);
  const note: Note | null = isOurs
    ? null
    : {
        id: `question-resolved:${questionId}`,
        // A room's agent id has no conversation here, so its Note goes to Main's.
        agent: question.room ? undefined : question.agent,
        text: resolvedNoteText(question, outcome),
        at: now,
      };
  return { questions: withoutQuestion(questions, questionId), note };
}

/** Applies one of the dialog's own actions. */
export function reduceQuestionAction(
  questions: QuestionsState,
  action: QuestionAction,
): QuestionsState {
  switch (action.type) {
    case "questionSending": {
      const others = questions.sendingIds.filter((id) => id !== action.id);
      return { ...questions, sendingIds: action.isSending ? [...others, action.id] : others };
    }
    case "questionStale": {
      const isWaiting = questions.waiting.some((question) => question.id === action.id);
      if (!isWaiting || questions.staleIds.includes(action.id)) return questions;
      return { ...questions, staleIds: [...questions.staleIds, action.id] };
    }
    case "questionClosed":
      return withoutQuestion(questions, action.id);
    case "questionsHidden": {
      // Hide takes every Show back.
      if (action.isHidden) return { ...questions, isHidden: true, shownIds: [] };
      const { id } = action;
      const others = questions.shownIds.filter((other) => other !== id);
      return { ...questions, isHidden: false, shownIds: id ? [...others, id] : others };
    }
  }
}
