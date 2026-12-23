// Shape checks for the question events. The page must not crash on a stale
// server's payload, so everything passes through here before the store.
import { dictList, isDict, isTime, stringOr } from "../parseFields";
import type { Dict } from "../parseFields";
import type {
  AskedQuestion,
  Question,
  QuestionEvent,
  QuestionOption,
  QuestionOutcome,
  QuestionResolved,
  QuestionRoom,
} from "./types";

const OUTCOMES: readonly QuestionOutcome[] = ["answered", "skipped", "timed_out", "cancelled"];

/** An option, kept only with a non-empty label (else an empty list). */
function parseOption(item: Dict): QuestionOption[] {
  if (typeof item.label !== "string" || !item.label) return [];
  return [{ label: item.label, description: stringOr(item.description, "") }];
}

/** A question, kept only with non-empty text (else an empty list). */
function parseAsked(item: Dict): AskedQuestion[] {
  if (typeof item.question !== "string" || !item.question) return [];
  return [
    {
      question: item.question,
      header: stringOr(item.header, ""),
      options: dictList(item.options).flatMap(parseOption),
      multiSelect: item.multiSelect === true,
      recommended: stringOr(item.recommended, null),
    },
  ];
}

/**
 * The room a question came from. The bridge's `fromRoom` or any one field with text is
 * enough, so a half-filled event never reads as the owner's own agent asking.
 */
function parseRoom(value: Dict): QuestionRoom | null {
  const room = {
    id: stringOr(value.room, ""),
    name: stringOr(value.roomName, ""),
    ask: stringOr(value.ask, ""),
    note: stringOr(value.note, ""),
    askerId: stringOr(value.askerId, ""),
    askerKey: stringOr(value.askerKey, ""),
  };
  return value.fromRoom === true || Object.values(room).some(Boolean) ? room : null;
}

function parseQuestion(value: unknown): Question {
  if (!isDict(value) || typeof value.id !== "string" || !value.id)
    throw new Error("question: missing id");
  const questions = dictList(value.questions).flatMap(parseAsked);
  // An empty dialog can't be answered.
  if (questions.length === 0) throw new Error("question: no questions");
  return {
    id: value.id,
    agent: stringOr(value.agent, ""),
    asker: stringOr(value.asker, ""),
    route: stringOr(value.route, ""),
    repo: stringOr(value.repo, ""),
    room: parseRoom(value),
    questions,
    at: isTime(value.at) ? value.at : Date.now(),
  };
}

function parseResolved(value: unknown): QuestionResolved {
  if (!isDict(value) || typeof value.questionId !== "string" || !value.questionId)
    throw new Error("question_resolved: missing questionId");
  return {
    questionId: value.questionId,
    agent: stringOr(value.agent, ""),
    outcome: OUTCOMES.find((outcome) => outcome === value.outcome) ?? "cancelled",
  };
}

/**
 * Parses a `question` or `question_resolved` event.
 *
 * @returns null for another event's name. Throws on an event missing what it is keyed on.
 */
export function parseQuestionEvent(name: string, value: unknown): QuestionEvent | null {
  if (name === "question") return { type: "question", data: parseQuestion(value) };
  if (name === "question_resolved")
    return { type: "question_resolved", data: parseResolved(value) };
  return null;
}
