// POST /api/question/answer: the owner's answer (or skip) to an agent's question.
import { request } from "../client";
import { isDict } from "../parseFields";
import type { QuestionAnswers } from "./types";

/**
 * POST /api/question/answer: answers (keyed by question text) or, with null, skips.
 *
 * @returns true when taken; false when the question had already ended (stale).
 * Throws UnauthorizedError on 401, else an Error with the server's words (400, 502, unreachable).
 */
export async function answerQuestion(
  id: string,
  answers: QuestionAnswers | null,
): Promise<boolean> {
  const body = answers === null ? { id, skipped: true } : { id, answers };
  const reply = await request("/api/question/answer", body);
  return isDict(reply) && reply.answered === true;
}
