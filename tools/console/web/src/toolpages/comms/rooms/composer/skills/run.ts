// Running a picked or typed skill: a room skill is an ask everyone here sees, yours goes to
// your Main with its own folder, so the one shown is the one that runs. Nothing is sent twice.
import { RequestError, runCommand, UnauthorizedError } from "../../../../../api";
import type { CommandRow } from "../../../../../api";
import { askAgent } from "../../../../../api/rooms";
import type { ThreadName } from "../../../../../api/rooms";
import { refreshThread, settle, UNSURE_WORDS, withLimit } from "../../../../../rooms";
import type { Ran, RowMessage } from "../parts";

const ASKED_NOTE = "Asked the room agent. The answer shows in Agent.";
const SENT_NOTE = "Sent to your Main. It answers on Home, where only you see it.";
const NO_MAIN = "Main isn't running, so your skill can't run. Start it on Home.";

export interface SkillContext {
  room: string;
  thread: ThreadName;
  /** Why room skills can't be used here at all; null when they can. */
  roomOff: string | null;
  /** The room's skills now; null while they aren't all read. */
  roomRows: CommandRow[] | null;
  /** Null when Main isn't running. */
  mainId: string | null;
}

const kept = (words: string): Ran => ({ kind: "kept", words });
const nothingSent = (why: string) => `${why}. Nothing was sent.`;

/** @returns why Send would send nothing, in words; null when it would run. */
export function skillRefusal(message: RowMessage, context: SkillContext): string | null {
  if (message.row.source !== "room") return context.mainId === null ? NO_MAIN : null;
  const { roomOff, roomRows } = context;
  if (roomOff) return nothingSent(roomOff);
  // It may have changed or gone since it was picked. Unread: the daemon decides.
  const now = roomRows?.find((row) => row.path === message.row.path);
  if (roomRows && !now) return nothingSent(`/${message.name} isn't a room skill here now`);
  return now && !now.supported ? nothingSent(`/${message.name}: ${now.reason}`) : null;
}

async function runRoomSkill(message: RowMessage, context: SkillContext): Promise<Ran> {
  const { room, thread } = context;
  try {
    const result = await settle(() => askAgent(room, message.text));
    if (result.kind !== "sent") return result;
    return { kind: "sent", note: thread === "chat" ? ASKED_NOTE : "" };
  } finally {
    refreshThread(room, "agent");
  }
}

async function runYourSkill({ name, args, row }: RowMessage, mainId: string): Promise<Ran> {
  try {
    const request = { agent: mainId, name, args, source: row.path ?? undefined };
    const outcome = await withLimit(runCommand(request));
    return { kind: "sent", note: outcome.kind === "text" ? outcome.text : SENT_NOTE };
  } catch (failure) {
    if (failure instanceof UnauthorizedError) throw failure;
    return kept(failure instanceof RequestError ? failure.message : UNSURE_WORDS);
  }
}

/** @throws Error with the daemon's words when it refuses an ask; UnauthorizedError on a 401. */
export async function runSkill(message: RowMessage, context: SkillContext): Promise<Ran> {
  const refusal = skillRefusal(message, context);
  if (refusal) return kept(refusal);
  if (message.row.source === "room") return runRoomSkill(message, context);
  // skillRefusal has turned a missing Main away.
  return runYourSkill(message, context.mainId as string);
}
