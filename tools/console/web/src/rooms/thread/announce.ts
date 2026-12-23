// What is said aloud when messages arrive (U42 plan 3.7). Pure. Every line starts with a console
// word and then the key, so no name or text can pose as another's.
import type { RoomMessage } from "../../api/rooms";
import { proseText } from "../../markdown";
import { personWords } from "./rows/personWords";

const TEXT_CHARS = 200;

const clipped = (text: string) => proseText([...text].slice(0, TEXT_CHARS).join(""));

const authorOf = (message: RoomMessage) => ({
  name: message.authorName,
  keyShort: message.keyShort,
});

const authorWords = (message: RoomMessage) => personWords(authorOf(message));

/** `on your PC`, or whose: a reply's and a question's runner is whoever signed it. */
const whosePc = (message: RoomMessage) =>
  message.mine ? "on your PC" : `on ${personWords(message.runner ?? authorOf(message))}'s PC`;

/** One message's own line; null for a kind that has none. */
function lineFor(message: RoomMessage): string | null {
  const { kind, text } = message;
  if (kind === "chat" && text) return `Message from ${authorWords(message)}: ${clipped(text)}`;
  if (kind === "ask" && text) {
    return `Question to the room agent from ${authorWords(message)}: ${clipped(text)}`;
  }
  if (kind === "reply" && text) {
    return `Reply from the room agent ${whosePc(message)}: ${clipped(text)}`;
  }
  const first = message.questions?.[0];
  if (kind === "question" && first) {
    return `Question from the room agent ${whosePc(message)}: ${clipped(first.question)}`;
  }
  if (kind === "answer" && message.answers) return `Answer from ${authorWords(message)}`;
  return null;
}

/** The words for what arrived: one message's line, else a count. "" for nothing. */
export function announceWords(added: readonly RoomMessage[]): string {
  if (added.length === 0) return "";
  const line = added.length === 1 ? lineFor(added[0]) : null;
  return line ?? `${added.length} new ${added.length === 1 ? "entry" : "entries"}`;
}
