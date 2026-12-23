// Which chat rows the page's reply panel shows (ds3 frame spec 3.8, plan decision 9).
// Web messages carry no turn id, so the panel can't pick "the" reply to a queued
// question: it lists every reply from Main that comes after the page's own message.
// That is honest about a queued send (the earlier turn's reply shows first) and
// never attributes a reply to the wrong question.
import { isRowFor } from "../../../state";
import type { LocalMessage } from "../../../state";
import { toMs } from "../../../time";

/**
 * Main's chat replies after the row with `messageId`, oldest first; none until that row
 * has arrived. Other agents' rows, notes, actions and earlier rows are left out.
 *
 * @param mainId Main's id from the tree; null before there is one.
 */
export function repliesAfter(
  messages: readonly LocalMessage[],
  messageId: string,
  mainId: string | null,
): LocalMessage[] {
  const index = messages.findIndex((message) => message.id === messageId);
  if (index < 0) return [];
  return messages
    .slice(index + 1)
    .filter(
      (message) =>
        message.role === "claude" && message.kind === "chat" && isRowFor(message, mainId, null),
    );
}

/**
 * Epoch ms from which Main's live text belongs to the page's question: after its last finished
 * reply, else after the send (a stream already running then is an earlier turn's, such as Home's).
 */
export function streamsFrom(replies: readonly LocalMessage[], sentAt: number): number {
  return replies.length > 0 ? toMs(replies[replies.length - 1].at) : sentAt;
}

/** The page's message as a row still sending, until its own row arrives on the stream. */
export function standInRow({
  id,
  text,
  at,
}: {
  id: string;
  text: string;
  at: number;
}): LocalMessage {
  return { id, role: "you", kind: "chat", text, at, delivery: "sending" };
}
