// Where a room's message goes: chat text to the chat, agent text to an ask, `/name` to the
// source that owns the row. One press is one POST.
import { askAgent, sendChat } from "../../../../../api/rooms";
import type { ThreadName } from "../../../../../api/rooms";
import { refreshThread, settle, tooLongWords } from "../../../../../rooms";
import type { ComposerMessage, SendOutcome } from "../../../../../shell/home/composer";
import type { RoomSource } from "../parts";
import { resolve } from "./resolve";

export interface SendContext {
  room: string;
  thread: ThreadName;
  commands: RoomSource;
  skills: RoomSource;
  /** Shows a sent command's note above the box. */
  say(note: string): void;
}

/**
 * Sends `message` to the room and thread in `context`.
 * @throws Error with words on a definite refusal; UnauthorizedError on a 401.
 */
export async function roomSend(
  message: ComposerMessage,
  context: SendContext,
): Promise<SendOutcome> {
  const { room, thread, commands, skills, say } = context;
  const tooLong = tooLongWords(message.text);
  if (tooLong) return { kind: "kept", words: tooLong };
  if (message.kind === "text") {
    const post = thread === "chat" ? sendChat : askAgent;
    try {
      return await settle(() => post(room, message.text));
    } finally {
      // Whatever the answer, so an unsure send can be checked at once.
      refreshThread(room, thread);
    }
  }
  const found = resolve(message, commands, skills);
  if ("words" in found) return { kind: "kept", words: found.words };
  const source = found.row.kind === "skill" ? skills : commands;
  const ran = await source.run({ ...message, row: found.row });
  if (ran.kind === "kept") return ran;
  say(ran.note);
  return { kind: "sent" };
}
