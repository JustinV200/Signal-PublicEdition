// A thread's messages as the rows the log draws (U42 plan 3.4). Pure. The rows' messages, end to
// end, are the view's messages in the view's order, less a `didn't answer` that a held skip
// already says. Nothing is ordered by time: a time only splits or joins its sender's neighbours.
import type { MessageKind, NamedKey, RoomMessage, SeenRow } from "../../../api/rooms";
import { shownAt } from "../../said";
import type { Divider } from "./unreadDivider";

type SeenLogRow = {
  kind: "seen";
  key: string;
  readers: readonly NamedKey[];
  isEveryone: boolean;
};

export type LogRow =
  | {
      kind: "run";
      key: string;
      /** One author, one kind of head. */
      messages: readonly RoomMessage[];
      /** question: its ask. answer: its question. Null when that isn't held. */
      about: RoomMessage | null;
      /** answer: a held skip names the same question. */
      isLate: boolean;
    }
  | { kind: "note"; key: string; message: RoomMessage }
  | { kind: "unknown"; key: string; messages: readonly RoomMessage[] }
  | { kind: "divider"; key: "unread"; words: string }
  | SeenLogRow;

export interface RowOptions {
  divider: Divider | null;
  memberKeys: readonly string[] | null;
  you: string;
}

type Held = { messages: readonly RoomMessage[]; seen: readonly SeenRow[] };

const RUN_WINDOW_MS = 5 * 60_000;
/** The kinds whose neighbours share one head. */
const JOINING: readonly MessageKind[] = ["chat", "ask", "reply"];
/** What a question or an answer is about. */
const ABOUT: Partial<Record<MessageKind, MessageKind>> = { question: "ask", answer: "question" };

const isNote = ({ kind, answers }: RoomMessage) =>
  kind === "compact" ||
  kind === "clear" ||
  kind === "stop" ||
  kind === "skip" ||
  (kind === "answer" && answers === null);

/** Whether `next` belongs under the head of the run that `first` started. */
function joins(first: RoomMessage, next: RoomMessage): boolean {
  return (
    JOINING.includes(next.kind) &&
    first.kind === next.kind &&
    first.author === next.author &&
    (next.kind !== "reply" || first.ask === next.ask) &&
    (first.placedAt === null) === (next.placedAt === null) &&
    // From the run's first message, either way round; a time that can't be read is NaN.
    Math.abs(Date.parse(shownAt(next)) - Date.parse(shownAt(first))) <= RUN_WINDOW_MS
  );
}

/** The `Seen by` rows by the message each follows. */
function seenRows(messages: Held["messages"], seen: Held["seen"], options: RowOptions) {
  const readersOf = new Map(seen.map((row) => [row.hash, row.readers]));
  const rows = new Map<string, SeenLogRow>();
  // Who has read this message or one further down: read to there is read to here.
  const further = new Set<string>();
  for (let at = messages.length - 1; at >= 0; at -= 1) {
    const { hash, author } = messages[at];
    const readers = readersOf.get(hash);
    if (!readers?.length) continue;
    readers.forEach((reader) => further.add(reader.key));
    const others = options.memberKeys?.filter((key) => key !== options.you && key !== author) ?? [];
    const isEveryone = others.length > 1 && others.every((key) => further.has(key));
    rows.set(hash, { kind: "seen", key: `seen ${hash}`, readers, isEveryone });
  }
  return rows;
}

/** Adds `message` to `rows`: onto the last row when they go together, else as a new one. */
function addMessage(
  rows: LogRow[],
  message: RoomMessage,
  byHash: ReadonlyMap<string, RoomMessage>,
  skipped: ReadonlySet<string | null>,
): void {
  const last = rows.at(-1);
  const key = message.hash;
  if (message.kind === "unknown") {
    if (last?.kind !== "unknown") rows.push({ kind: "unknown", key, messages: [message] });
    else rows[rows.length - 1] = { ...last, messages: [...last.messages, message] };
  } else if (isNote(message)) {
    rows.push({ kind: "note", key, message });
  } else if (last?.kind === "run" && joins(last.messages[0], message)) {
    rows[rows.length - 1] = { ...last, messages: [...last.messages, message] };
  } else {
    const named = message.kind === "question" ? message.ask : message.question;
    const found = named === null ? undefined : byHash.get(named);
    const about = found && found.kind === ABOUT[message.kind] ? found : null;
    const isLate = message.kind === "answer" && skipped.has(message.question);
    rows.push({ kind: "run", key, messages: [message], about, isLate });
  }
}

/** The log's rows, in the thread's order. */
export function logRows({ messages, seen }: Held, options: RowOptions): LogRow[] {
  const byHash = new Map(messages.map((one) => [one.hash, one]));
  const skipped = new Set(
    messages.filter((one) => one.kind === "skip" && one.question).map((one) => one.question),
  );
  const seenAfter = seenRows(messages, seen, options);
  const rows: LogRow[] = [];
  for (const message of messages) {
    const { divider } = options;
    if (divider?.before === message.hash) {
      rows.push({ kind: "divider", key: "unread", words: divider.words });
    }
    const isSaidBySkip =
      message.kind === "answer" && message.answers === null && skipped.has(message.question);
    if (!isSaidBySkip) addMessage(rows, message, byHash, skipped);
    const read = seenAfter.get(message.hash);
    if (read) rows.push(read);
  }
  return rows;
}
