// The dialog's words, pure: the time left, the hidden strip, the phone's Needs
// you row and the asker's name.
import { QUESTION_TIMEOUT_MS } from "../api";
import type { AgentTree, Question } from "../api";
import { agentLabel, findAgent } from "../state";
import { toMs } from "../time";
import type { TimeLike } from "../time";

const MS_PER_MINUTE = 60_000;
const UNDER_A_MINUTE = "under a minute";
/** Who a room's question is from: never the agent's own name, which the room can shape. */
const ROOM_ASKER = "the room agent";

/** Whole minutes left before the daemon skips (rounded up); null under a minute, or past. */
export function minutesLeft(at: TimeLike, now: number): number | null {
  const left = toMs(at) + QUESTION_TIMEOUT_MS - now;
  return left < MS_PER_MINUTE ? null : Math.ceil(left / MS_PER_MINUTE);
}

/** `Skipped by itself in 14 min` or `... in under a minute`. */
export function timeLeftWords(at: TimeLike, now: number): string {
  const minutes = minutesLeft(at, now);
  return `Skipped by itself in ${minutes === null ? UNDER_A_MINUTE : `${minutes} min`}`;
}

/**
 * The hidden strip: `2 questions wait`; one on the desk names its asker, on the phone it
 * doesn't, except the room agent.
 *
 * @param isRoom whether the first question is a room's; never told from the asker's name.
 */
export function stripWords(
  count: number,
  asker: string,
  isPhone: boolean,
  isRoom: boolean,
): string {
  if (count > 1) return `${count} questions wait`;
  return isPhone && !isRoom ? "1 question waits" : `1 question from ${asker} waits`;
}

/** The phone's Needs you row: `Question from Job applications · 14 min left`. */
export function questionNeedWords(asker: string, at: TimeLike, now: number): string {
  const minutes = minutesLeft(at, now);
  return `Question from ${asker} · ${minutes === null ? UNDER_A_MINUTE : `${minutes} min`} left`;
}

/** The asker's name: `the room agent` for a room's question, else its tree name when it is there, else the event's `asker`, its id, or `An agent`. */
export function askerName(tree: AgentTree | null, question: Question): string {
  if (question.room) return ROOM_ASKER;
  const node = findAgent(tree, question.agent);
  return node ? agentLabel(node) : question.asker || question.agent || "An agent";
}
