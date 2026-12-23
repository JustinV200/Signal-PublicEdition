// The questions slice's state and actions (AppState.questions).
import type { Question } from "../../api";

export interface QuestionsState {
  /** Waiting questions, oldest first, one per id. */
  waiting: readonly Question[];
  /** Ids this page has an answer or skip in flight for: their resolved event writes no Note. */
  sendingIds: readonly string[];
  /** Ids whose answer from this page came back `answered: false`: the dialog shows the stale alert. */
  staleIds: readonly string[];
  /** Collapsed to the strip (Hide or Esc). Back to false whenever the queue empties. */
  isHidden: boolean;
  /** Questions the owner tapped Show for, the latest last; only a room's matters. Hide empties it. */
  shownIds: readonly string[];
}

export type QuestionAction =
  | { type: "questionSending"; id: string; isSending: boolean }
  | { type: "questionStale"; id: string }
  /** Answered from this page, or Close after the stale alert: leaves at once, no Note. */
  | { type: "questionClosed"; id: string }
  /** Hide, or Show (from the strip or Home's Needs you list) with the id of the one it names. */
  | { type: "questionsHidden"; isHidden: boolean; id?: string };
