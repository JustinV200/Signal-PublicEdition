// The Needs you section's words, pure: the head, who a wait is from, its priority, the
// result line after an answer, Done, Snooze or Undo, and the Snooze choices' labels. Each
// result pairs its words with a shape, so a kept answer never reads by colour alone.
import type {
  AgentTree,
  AnswerReply,
  BulkReply,
  NeedItem,
  NeedsYouData,
  SnoozePreset,
} from "../api";
import { askerName } from "../state";
import { formatClock, formatDayClock, isSameDay } from "../time";
import type { TimeLike } from "../time";
import type { MarkShape } from "../ui";

/** How many characters of a quoted answer the result line shows. */
const QUOTE_CHARS = 60;
/** The morning snooze's hour (the server's MORNING_HOUR). */
const MORNING_HOUR = 8;
/** Past this many refs the result line gives a count instead of the list. */
const LISTED_REFS = 3;

/** A result line: a shape (check done or kept, square kept) and its words. */
export interface ResultWords {
  shape: MarkShape;
  text: string;
}

/** `10:00` for today, else `Thu 10 Dec 10:00`-style via the day label. */
function clockWords(at: TimeLike, now: number): string {
  return isSameDay(at, now) ? formatClock(at) : formatDayClock(at, now);
}

/** `Waiting on you · 4`, plus `· 1 snoozed, back at 08:00` when any sleep. */
export function headWords(data: NeedsYouData, now: number): string {
  const { count, snoozed } = data;
  const base = `Waiting on you · ${count}`;
  if (snoozed.count === 0) return base;
  const back = snoozed.nextUntil ? `, back at ${clockWords(snoozed.nextUntil, now)}` : "";
  return `${base} · ${snoozed.count} snoozed${back}`;
}

/** `from Job applications` (the logging agent's name), else `from <source>`. */
export function whoWords(item: NeedItem, tree: AgentTree | null): string {
  if (item.logger) return `from ${askerName(tree, item.logger)}`;
  return `from ${item.source || "the brief"}`;
}

/** `urgent`, `high priority`, `low priority`; null for normal (it says nothing). */
export function priorityWords(priority: string): string | null {
  if (priority === "urgent") return "urgent";
  if (priority === "high" || priority === "low") return `${priority} priority`;
  return null;
}

function quoted(value: string): string {
  const cut = value.length > QUOTE_CHARS ? `${value.slice(0, QUOTE_CHARS)}…` : value;
  return `"${cut}"`;
}

/** Why a kept answer wasn't sent, for the outcomes that name a reason. */
function keptBecause(reply: AnswerReply, source: string): string {
  if (reply.outcome === "agent_gone") return ", because the agent that asked isn't running";
  if (reply.outcome === "daemon_down") return ", because the sessions daemon isn't running";
  return ` for ${source || "its logger"} to pick up`;
}

/**
 * The line after an answer. Sent reads `✓` with the agent's name; kept answers read `■` and
 * name the brief heads-up (`H9`) that says so, or the wait itself if the note failed.
 *
 * @param agentName The logging agent's name (for a sent answer).
 * @param source The wait's source (for an answer with no agent to tell).
 */
export function answerResultWords(
  reply: AnswerReply,
  value: string,
  agentName: string,
  source: string,
): ResultWords {
  const head = `${reply.ref} answered ${quoted(value)}`;
  if (reply.outcome === "sent") {
    const later = reply.queued ? "; it reads it after its current turn" : "";
    return { shape: "check", text: `${head}: sent to ${agentName}${later}` };
  }
  if (reply.outcome === "applied") {
    return { shape: "check", text: `${head}: saved to profile.md for jobhunt's next run` };
  }
  const where = reply.noteRef
    ? `kept in the brief as ${reply.noteRef}`
    : `kept on ${reply.ref} in the brief`;
  const why = reply.noteRef ? keptBecause(reply, source) : "";
  return { shape: "square", text: `${head}: ${where}${why}` };
}

function waits(count: number): string {
  return count === 1 ? "1 wait" : `${count} waits`;
}

function refsWords(refs: string[]): string {
  return refs.length <= LISTED_REFS ? refs.join(", ") : waits(refs.length);
}

/** The line after Done, Snooze or Undo: `Closed W3, W5`, `Snoozed W4 until 08:00`, `Reopened 2 waits`. */
export function bulkResultWords(
  kind: "done" | "snooze" | "undo",
  reply: BulkReply,
  now: number,
): ResultWords {
  if (reply.changed.length === 0) return { shape: "square", text: "Nothing changed" };
  if (kind === "undo") return { shape: "check", text: `Reopened ${waits(reply.changed.length)}` };
  if (kind === "done") return { shape: "check", text: `Closed ${refsWords(reply.changed)}` };
  const until = reply.until ? ` until ${clockWords(reply.until, now)}` : "";
  return { shape: "check", text: `Snoozed ${refsWords(reply.changed)}${until}` };
}

/** The Snooze select's label: `In 1 hour`, `Until 8:00` (before 08:00) or `Until 8:00 tomorrow`, `For a week`. */
export function snoozeLabel(preset: SnoozePreset, now: number): string {
  if (preset === "hour") return "In 1 hour";
  if (preset === "week") return "For a week";
  return new Date(now).getHours() < MORNING_HOUR ? "Until 8:00" : "Until 8:00 tomorrow";
}
