// Shape checks for the Needs you routes' JSON. Titles, details, sources and option labels
// come from sessions and producers (some from mail or texts): they are only ever rendered
// as text, and every field passes a check here first.
import { dictList, isDict, numberOrNull, stringOr } from "../parseFields";
import type { Dict } from "../parseFields";
import type {
  AnswerOutcomeName,
  AnswerReply,
  Ask,
  AskType,
  BulkReply,
  NeedItem,
  NeedsYouData,
} from "./types";

const ASK_TYPES: readonly AskType[] = ["yes_no", "choice", "text", "done", "long_text", "date"];
const OUTCOMES: readonly AnswerOutcomeName[] = [
  "sent",
  "agent_gone",
  "daemon_down",
  "no_agent",
  "applied",
];
/** A choice needs at least two labels to be a choice. */
const MIN_OPTIONS = 2;
const UNEXPECTED = "unexpected reply";

function strings(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

/** The ask, or null for none, an unknown type, or a choice with fewer than two labels. */
function parseAsk(value: unknown): Ask | null {
  if (!isDict(value)) return null;
  const type = ASK_TYPES.find((name) => name === value.type);
  if (!type) return null;
  const options = type === "choice" ? strings(value.options) : [];
  if (type === "choice" && options.length < MIN_OPTIONS) return null;
  return { type, options, canDecline: value.decline === true && type !== "done" };
}

/** An item, kept only with a seq and a ref (else an empty list). */
function parseItem(row: Dict): NeedItem[] {
  const seq = numberOrNull(row.seq);
  if (seq === null || typeof row.ref !== "string" || !row.ref) return [];
  return [
    {
      seq,
      ref: row.ref,
      at: stringOr(row.at, null),
      title: stringOr(row.title, ""),
      detail: stringOr(row.detail, ""),
      priority: stringOr(row.priority, "normal"),
      source: stringOr(row.source, ""),
      isUntrusted: row.untrusted === true,
      ask: parseAsk(row.ask),
      logger: stringOr(row.logger, ""),
    },
  ];
}

/** GET /api/needs-you. Throws `unexpected reply` when it isn't an object. */
export function parseNeedsYou(raw: unknown): NeedsYouData {
  if (!isDict(raw)) throw new Error(UNEXPECTED);
  const snoozed = isDict(raw.snoozed) ? raw.snoozed : {};
  return {
    items: dictList(raw.items).flatMap(parseItem),
    count: numberOrNull(raw.count) ?? 0,
    more: numberOrNull(raw.more) ?? 0,
    snoozed: {
      count: numberOrNull(snoozed.count) ?? 0,
      nextUntil: stringOr(snoozed.next_until, null),
    },
  };
}

/** POST /api/needs-you/answer. Throws `unexpected reply` for an unknown outcome. */
export function parseAnswerReply(raw: unknown): AnswerReply {
  if (!isDict(raw) || typeof raw.ref !== "string") throw new Error(UNEXPECTED);
  const outcome = OUTCOMES.find((name) => name === raw.outcome);
  if (!outcome) throw new Error(UNEXPECTED);
  return {
    ref: raw.ref,
    outcome,
    agent: stringOr(raw.agent, null),
    queued: raw.queued === true,
    noteRef: stringOr(raw.note_ref, null),
  };
}

/** The reply of Done, Snooze and Undo. Throws `unexpected reply` when it isn't an object. */
export function parseBulkReply(raw: unknown): BulkReply {
  if (!isDict(raw)) throw new Error(UNEXPECTED);
  return {
    op: stringOr(raw.op, ""),
    changed: strings(raw.changed),
    skipped: strings(raw.skipped),
    until: stringOr(raw.until, null),
  };
}
