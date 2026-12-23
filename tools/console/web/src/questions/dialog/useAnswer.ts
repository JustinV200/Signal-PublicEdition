// Sends the owner's answer (or skip) to a question and tells the store how it
// went: sent from here (so the resolved event writes no Note), then closed or stale.
import { answerQuestion } from "../../api";
import type { QuestionAnswers } from "../../api";
import { useAgentCall } from "../../agents";
import { focusInput } from "../../input";
import { useStore } from "../../state";

export interface QuestionAnswering {
  /** Sends the answers keyed by question text, or skips with null. */
  send: (answers: QuestionAnswers | null) => void;
  isPending: boolean;
  /** The last failure's words (a refusal, the daemon down); null otherwise. */
  error: string | null;
}

/** The request state for question `questionId`; a 401 signs the page out. */
export function useAnswer(questionId: string): QuestionAnswering {
  const { dispatch } = useStore();
  const call = useAgentCall();
  const send = (answers: QuestionAnswers | null) =>
    call.run(async () => {
      // Marked first: the resolved event can arrive before this POST's reply, and must not write a Note.
      dispatch({ type: "questionSending", id: questionId, isSending: true });
      try {
        const isAnswered = await answerQuestion(questionId, answers);
        dispatch(
          isAnswered
            ? { type: "questionClosed", id: questionId }
            : { type: "questionStale", id: questionId },
        );
        if (isAnswered) focusInput();
      } finally {
        dispatch({ type: "questionSending", id: questionId, isSending: false });
      }
    });
  return { send, isPending: call.isPending, error: call.error };
}
