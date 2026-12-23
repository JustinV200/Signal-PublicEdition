// The Note's words for a question that went away without this page answering it.
import type { Question, QuestionOutcome } from "../../api";
import { roomText } from "./roomText";

/** How long a question's name may be in a Note before it is cut. */
export const NOTE_NAME_MAX_CHARS = 60;

/**
 * The ask's header, else its first question's text, cut to the limit with `…`. A room's
 * is marked before it is cut; the owner's own header is left whole.
 */
function questionName(question: Question): string {
  const first = question.questions[0];
  const header = first.header.trim();
  if (question.room) return roomText(header || first.question, NOTE_NAME_MAX_CHARS - 1);
  if (header) return header;
  const text = first.question;
  return text.length > NOTE_NAME_MAX_CHARS ? `${text.slice(0, NOTE_NAME_MAX_CHARS - 1)}…` : text;
}

const OUTCOME_WORDS: Record<QuestionOutcome, string> = {
  answered: "answered elsewhere",
  skipped: "skipped elsewhere",
  timed_out: "skipped by itself after 15 minutes",
  cancelled: "ended before an answer",
};

/**
 * Why a question vanished, naming it (`question_resolved` carries no answer text). A room's
 * says whose it was, and puts the room's words on their own labelled line.
 */
export function resolvedNoteText(question: Question, outcome: QuestionOutcome): string {
  const name = questionName(question);
  if (question.room)
    return `The room agent's question ${OUTCOME_WORDS[outcome]}\nQuestion: ${name}`;
  return `Question ${OUTCOME_WORDS[outcome]}: ${name}`;
}
