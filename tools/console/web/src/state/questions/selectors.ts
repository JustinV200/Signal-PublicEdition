// Reads on the questions slice.
import { QUESTION_STALE_MS } from "../../api";
import type { Question } from "../../api";
import { toMs } from "../../time";
import type { QuestionsState } from "./types";

/** Where a question stands in line: the lowest is on screen. */
function rank(question: Question, shownIds: readonly string[]): number {
  if (question.room === null) return -Number.MAX_SAFE_INTEGER;
  const shownAt = shownIds.indexOf(question.id);
  return shownAt < 0 ? 1 : -shownAt;
}

/**
 * The questions still worth showing, in the order to answer them: the owner's own agents'
 * first, so a room can never stand in front of the owner's own; then the rooms' the owner
 * tapped Show for, the latest first; then the other rooms'; oldest first otherwise. One past
 * the daemon's timeout is hidden, which clears a ghost whose `question_resolved` was missed
 * in a stream drop.
 */
export function openQuestions(questions: QuestionsState, now: number): readonly Question[] {
  return questions.waiting
    .filter((question) => now < toMs(question.at) + QUESTION_STALE_MS)
    .sort((a, b) => rank(a, questions.shownIds) - rank(b, questions.shownIds));
}
