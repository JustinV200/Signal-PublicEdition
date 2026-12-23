// Thread pages, messages, seen lines and working asks.
import { isDict } from "../../parseFields";
import type { Dict } from "../../parseFields";
import type {
  AskedQuestion,
  MessageKind,
  RoomMessage,
  SeenRow,
  ThreadPage,
  WorkingAsk,
} from "../types";
import { maybeNamedKey, namedKeys } from "./common";
import { count, flag, oneOf, required, rows, text, textOrNull, unchecked } from "./fields";

const KINDS: readonly MessageKind[] = [
  "chat",
  "ask",
  "reply",
  "compact",
  "clear",
  "request",
  "help",
  "stop",
  "question",
  "answer",
  "skip",
  "unknown",
];

const ANSWER_NUMBERS = ["1", "2", "3", "4"];

function option(value: unknown): AskedQuestion["options"][number] | null {
  if (!isDict(value)) return null;
  const { label, description } = value;
  if (typeof label !== "string" || !label || typeof description !== "string") return null;
  return { label, description };
}

/** One whole question, or null: a part of one could be read as another question. */
function asked(value: unknown): AskedQuestion | null {
  if (!isDict(value) || !Array.isArray(value.options)) return null;
  const { question, header, multi, recommended } = value;
  const options = value.options.map(option).filter((found) => found !== null);
  const isCount = options.length >= 2 && options.length <= 4;
  if (!isCount || options.length !== value.options.length) return null;
  if (typeof question !== "string" || !question || typeof header !== "string") return null;
  if (typeof multi !== "boolean") return null;
  if (recommended !== null && typeof recommended !== "string") return null;
  return { question, header, options, multi, recommended };
}

/** The 1 to 4 questions of a `question` item, or null when any isn't whole. */
function questions(value: unknown): AskedQuestion[] | null {
  if (!Array.isArray(value) || value.length < 1 || value.length > ANSWER_NUMBERS.length)
    return null;
  const built = value.map(asked).filter((found) => found !== null);
  return built.length === value.length ? built : null;
}

function isAnswers(value: unknown): value is Record<string, string> {
  if (!isDict(value)) return false;
  const given = Object.entries(value);
  return (
    given.length > 0 &&
    given.every(([number, words]) => ANSWER_NUMBERS.includes(number) && typeof words === "string")
  );
}

type Asked = Pick<RoomMessage, "questions" | "question" | "answers">;
const NOTHING_ASKED: Asked = { questions: null, question: null, answers: null };

/**
 * The question and answer fields, by the server's rule. Null when `kind` needs one that can't
 * be used, so that a broken answer never reads as "didn't answer".
 */
function askedFields(kind: MessageKind, row: Dict): Asked | null {
  if (kind === "question") {
    const found = questions(row.questions);
    return found && { ...NOTHING_ASKED, questions: found };
  }
  if (kind !== "answer" && kind !== "skip") return NOTHING_ASKED;
  const question = textOrNull(row.question);
  if (!question) return null;
  if (kind === "skip" || row.answers === null) return { ...NOTHING_ASKED, question };
  return isAnswers(row.answers) ? { ...NOTHING_ASKED, question, answers: row.answers } : null;
}

/** An unknown kind, or one whose own fields can't be used, reads as `unknown`, with no text. */
export function message(row: Dict): RoomMessage | null {
  const hash = text(row.hash);
  if (!hash) return null;
  const sent = oneOf(row.kind, KINDS, "unknown");
  const fields = askedFields(sent, row);
  const kind = fields ? sent : "unknown";
  return {
    hash,
    author: text(row.author),
    authorName: text(row.authorName),
    keyShort: text(row.keyShort),
    keyFull: text(row.keyFull),
    mine: flag(row.mine),
    at: text(row.at),
    placedAt: textOrNull(row.placedAt),
    kind,
    text: kind === "unknown" ? null : textOrNull(row.text),
    mentionsMe: flag(row.mentionsMe),
    ask: textOrNull(row.ask),
    asker: maybeNamedKey(row.asker),
    runner: maybeNamedKey(row.runner),
    ...(fields ?? NOTHING_ASKED),
  };
}

export function seenRow(row: Dict): SeenRow | null {
  const hash = text(row.hash);
  return hash ? { hash, readers: namedKeys(row.readers) } : null;
}

export function workingAsk(row: Dict): WorkingAsk | null {
  const ask = text(row.ask);
  const asker = maybeNamedKey(row.asker);
  const runner = maybeNamedKey(row.runner);
  if (!ask || !asker || !runner) return null;
  return {
    ask,
    asker,
    runner,
    mine: flag(row.mine),
    since: text(row.since),
    // Not the least-permissive rule: the contract says an unknown state reads as `working`.
    state: oneOf(row.state, ["waiting", "working", "asking", "unanswered"], "working"),
    run: textOrNull(row.run),
  };
}

/** GET …/thread. @throws Error when the reply isn't an object. */
export function parseThreadPage(raw: unknown): ThreadPage {
  return required(raw, (body) => ({
    messages: rows(body.messages, message),
    next: textOrNull(body.next),
    skipped: count(body.skipped),
    seen: rows(body.seen, seenRow),
    unchecked: unchecked(body.unchecked, ["seen"]),
  }));
}
