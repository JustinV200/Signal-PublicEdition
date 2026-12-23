// Wire types for the question dialog (m2 D8): the `question` and
// `question_resolved` events, in camelCase as the console bridge sends them
// (tools/console/src/signal_console/agents/bridge/translate.py).

/** The daemon's default question timeout (Settings.question_timeout_s, 900 s). */
// shortcut: assumes the default; put a deadline in the `question` event if the setting ever changes.
export const QUESTION_TIMEOUT_MS = 15 * 60_000;
/** A question older than this is past the timeout (mirrors live_view.py's QUESTION_STALE_S). */
export const QUESTION_STALE_MS = 930_000;

export interface QuestionOption {
  label: string;
  /** "" when the asker gave none. */
  description: string;
}

/** One question of an ask. */
export interface AskedQuestion {
  /** The question; answers are keyed by this exact text. */
  question: string;
  header: string;
  options: readonly QuestionOption[];
  multiSelect: boolean;
  /** The recommended option's label, or null. */
  recommended: string | null;
}

/** The room whose agent asked. A field the server didn't send is "". */
export interface QuestionRoom {
  id: string;
  name: string;
  /** The hash of the room ask the question belongs to. */
  ask: string;
  /** The daemon's own words about what an answer is. */
  note: string;
  /** The short id (`K7Q4-MZ2A`) of the member whose PC runs the agent. */
  askerId: string;
  /** That member's full identity key; not drawn (marking them needs the member list). */
  askerKey: string;
}

/** A question an agent asked the owner (one ask holds up to four questions). */
export interface Question {
  id: string;
  /** The asker's agent id: main or a manager; for a room, an id that isn't in the tree. */
  agent: string;
  /** The asker's name; "" when the server sent none. */
  asker: string;
  /** `console` or `dialog` (the desktop dialog shows it too); the first answer wins. */
  route: string;
  repo: string;
  /** Null when one of the owner's own agents asked. */
  room: QuestionRoom | null;
  questions: readonly AskedQuestion[];
  /** When the console first saw it. */
  at: string | number;
}

export type QuestionOutcome = "answered" | "skipped" | "timed_out" | "cancelled";

export interface QuestionResolved {
  questionId: string;
  agent: string;
  outcome: QuestionOutcome;
}

/** Answers keyed by question text. */
export type QuestionAnswers = Readonly<Record<string, string>>;

export type QuestionEvent =
  { type: "question"; data: Question } | { type: "question_resolved"; data: QuestionResolved };
