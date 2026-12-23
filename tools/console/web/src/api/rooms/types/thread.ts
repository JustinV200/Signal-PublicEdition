// Chat and agent threads (rooms contract part 6).
import type { Iso, NamedKey } from "./common";

export type MessageKind =
  | "chat"
  | "ask"
  | "reply"
  | "compact"
  | "clear"
  | "request"
  | "help"
  | "stop"
  | "question"
  | "answer"
  | "skip"
  /** A kind this version can't show; it has no text. */
  | "unknown";

/** One question of a room agent's; all text is untrusted. */
export interface AskedQuestion {
  question: string;
  /** May be "". */
  header: string;
  options: { label: string; description: string }[];
  multi: boolean;
  recommended: string | null;
}

export interface RoomMessage {
  /** The item's hash: unique, so also the React key. */
  hash: string;
  author: string;
  /** Untrusted; the key's short form when they gave none. */
  authorName: string;
  /** "" when not known. */
  keyShort: string;
  /** "" when not known. */
  keyFull: string;
  mine: boolean;
  at: Iso;
  /** About when this PC got it, when the sender's clock is ahead; else null: show `at`. */
  placedAt: Iso | null;
  kind: MessageKind;
  /** Plain text; markdown only when kind is "reply". */
  text: string | null;
  mentionsMe: boolean;
  /** reply, request, help: the ask they belong to. */
  ask: string | null;
  asker: NamedKey | null;
  /** Whose PC runs or ran it. */
  runner: NamedKey | null;
  /** kind question. */
  questions: AskedQuestion[] | null;
  /** answer, skip: the question's hash. */
  question: string | null;
  /** kind answer, by question number; null there: didn't answer. */
  answers: Readonly<Record<string, string>> | null;
}

export interface SeenRow {
  hash: string;
  readers: NamedKey[];
}

export interface ThreadPage {
  /** Oldest first. */
  messages: RoomMessage[];
  /** Pass as `before` for older ones; null at the start. */
  next: string | null;
  /** Items that couldn't be read. */
  skipped: number;
  seen: SeenRow[];
  /** `seen`: who has read it couldn't be checked. */
  unchecked: "seen"[];
}

export interface WorkingAsk {
  ask: string;
  asker: NamedKey;
  runner: NamedKey;
  mine: boolean;
  since: Iso;
  /** `asking`: the run waits on a question to its asker. */
  state: "waiting" | "working" | "asking" | "unanswered";
  /** The sessions run id, to follow a streamed reply on the PC that runs it; null when unknown. */
  run: string | null;
}
