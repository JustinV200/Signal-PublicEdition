// The Needs you routes (local door), each returning its parsed reply. A 401 throws
// UnauthorizedError; any other failure an Error with the server's words.
import { request } from "../client";
import { parseAnswerReply, parseBulkReply, parseNeedsYou } from "./parse";
import type { AnswerReply, BulkReply, NeedsYouData, SnoozePreset } from "./types";

const PATH = "/api/needs-you";

/** GET /api/needs-you: the open, awake waits. */
export async function getNeedsYou(): Promise<NeedsYouData> {
  return parseNeedsYou(await request(PATH));
}

/** POST /api/needs-you/answer: closes the wait with `value` and sends it to the agent that asked. */
export async function answerNeed(ref: string, value: string): Promise<AnswerReply> {
  return parseAnswerReply(await request(`${PATH}/answer`, { ref, value }));
}

/** POST /api/needs-you/done: closes waits without telling anyone. */
export async function markNeedsDone(refs: string[]): Promise<BulkReply> {
  return parseBulkReply(await request(`${PATH}/done`, { refs }));
}

/** POST /api/needs-you/snooze: hides waits until the preset's time. */
export async function snoozeNeeds(refs: string[], preset: SnoozePreset): Promise<BulkReply> {
  return parseBulkReply(await request(`${PATH}/snooze`, { refs, preset }));
}

/** POST /api/needs-you/undo: reopens what a Done or Snooze batch changed. */
export async function undoNeeds(op: string): Promise<BulkReply> {
  return parseBulkReply(await request(`${PATH}/undo`, { op }));
}
