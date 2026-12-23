// What a room command does when sent: Compact and Clear write (Clear only after a Yes), /model
// says where the model is changed. Nothing here is sent twice.
import type { CommandRow } from "../../../../../api";
import { clearThread, compactThread } from "../../../../../api/rooms";
import { refreshRoom, refreshThread, settle } from "../../../../../rooms";
import type { Ran, RowMessage } from "../parts";

const MODEL_WORDS = "Change the model in this room's Settings tab. Nothing was sent.";

const WRITES = {
  compact: { post: compactThread, note: "Compacted. The note is in Chat." },
  clear: { post: clearThread, note: "Cleared. The old thread is in log/archive/." },
};

export interface RunContext {
  /** The room on screen at the press: the write goes there, whatever is shown by the answer. */
  room: string;
  rows: CommandRow[];
  /** Asks before a Clear. */
  ask(): Promise<boolean>;
}

const kept = (words: string | null): Ran => ({ kind: "kept", words });

/** @returns why Send would send nothing, in words; null when it would act. */
export function commandRefusal(message: RowMessage, rows: CommandRow[]): string | null {
  const { name } = message.row;
  // A row picked earlier may have gone off since.
  const reason = rows.find((row) => row.name === name)?.reason;
  if (reason) return `/${name}: ${reason}. Nothing was sent.`;
  if (name === "model") return MODEL_WORDS;
  if (message.args.trim()) return `/${name} takes nothing after it. Nothing was sent.`;
  return null;
}

/** @throws Error with the daemon's words on a definite refusal; UnauthorizedError on a 401. */
export async function runRoomCommand(message: RowMessage, context: RunContext): Promise<Ran> {
  const refusal = commandRefusal(message, context.rows);
  if (refusal) return kept(refusal);
  const { name } = message.row;
  const write = name === "clear" ? WRITES.clear : WRITES.compact;
  if (name === "clear" && !(await context.ask())) return kept(null);
  try {
    const result = await settle(() => write.post(context.room));
    return result.kind === "sent" ? { kind: "sent", note: write.note } : result;
  } finally {
    // Whatever the answer: after a lost reply the thread is what tells.
    refreshThread(context.room, "agent");
    refreshThread(context.room, "chat");
    refreshRoom(context.room, ["agent"]);
  }
}
