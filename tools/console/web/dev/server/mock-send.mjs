// POST /api/send and /api/agent/send for the mock (split out of mock-server.mjs): the owner's
// row at once, then `sent`, and four seconds later the canned answer. A body that names an
// agent files both rows under it (`agent` on the event), as the real console does
// (server/dispatch.py); no agent, or main's id, is Main, and only Main's busy flag moves.
// "fail" in the text makes the daemon refuse it. `answer` ({ms, queued, stream}) shapes the
// flow: how long the answer waits, a `queued` delivery behind a busy Main, a reply that
// streams word by word first.
import { NOT_LINKED } from "../actions/mock-actions.mjs";
import { MAIN_ID, REPLY_STEP_MS, REPLY_STREAM_TEXT, streamReply } from "../mock-agents.mjs";
import { REPLY } from "../mock-seed.mjs";

const SENT_AFTER_MS = 300;
const BUSY_AFTER_MS = 400;
export const ANSWER_AFTER_MS = 4000;

/**
 * The send handler.
 * @param {object} deps {emit, emitDelivery, newId, now, json, setBusy, answer} from mock-server.mjs;
 *   `answer` is {ms, queued, stream}.
 * @returns {(res, body: object) => void} Answers 202 {id}, or 400 for a bad text or agent.
 */
export function makeSendHandler({ emit, emitDelivery, newId, now, json, setBusy, answer }) {
  // The finished canned answer; with `stream` it carries the stream's key, so it replaces the streamed text.
  function finish(text, filed, isMain, stream) {
    emit("message", {
      id: newId("m"),
      role: "claude",
      kind: "chat",
      at: now(),
      text: `You said: ${text}\n\n${REPLY}`,
      ...filed,
      ...stream,
    });
    if (isMain) setBusy(false);
  }

  // The canned answer; only a send to Main moves the busy flag (at once when the send queued).
  function answerLater(text, filed, isMain) {
    if (isMain) {
      if (answer.queued) setBusy(true);
      else setTimeout(() => setBusy(true), BUSY_AFTER_MS);
    }
    if (!answer.stream) return void setTimeout(() => finish(text, filed, isMain), answer.ms);
    const stream = { agent: filed.agent ?? MAIN_ID, messageId: newId("msg"), part: 0 };
    const part = { ...stream, text: REPLY_STREAM_TEXT, stepMs: REPLY_STEP_MS };
    setTimeout(
      () => streamReply(emit, part, () => finish(text, filed, isMain, stream)),
      Math.max(0, answer.ms - REPLY_STREAM_TEXT.split(" ").length * REPLY_STEP_MS),
    );
  }

  return function handleSend(res, body) {
    const { text, agent } = body;
    if (typeof text !== "string" || !text.trim()) return json(res, 400, { error: "text required" });
    // No agent (or null) is Main; anything else must be an agent id.
    if (agent != null && (typeof agent !== "string" || !agent))
      return json(res, 400, { error: "agent must be an agent id" });
    const filed = agent ? { agent } : {};
    const id = newId("m");
    emit("message", { id, role: "you", kind: "chat", at: now(), text, ...filed });
    json(res, 202, { id });
    // "fail" in the text simulates the daemon refusing the message.
    if (/fail/i.test(text)) {
      setTimeout(() => emitDelivery(id, "failed", NOT_LINKED), SENT_AFTER_MS);
      return;
    }
    setTimeout(() => emitDelivery(id, answer.queued ? "queued" : "sent"), SENT_AFTER_MS);
    answerLater(text, filed, !agent || agent === MAIN_ID);
  };
}
