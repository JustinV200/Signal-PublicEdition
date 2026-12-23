// Wire types for Home's Needs you list: the brief's open waits and the replies to
// answering, closing, snoozing and undoing them (camelCase, as parse.ts reads them from
// the console's snake_case JSON; routes: tools/console/src/signal_console/server/routes/needs_you).

export type AskType = "yes_no" | "choice" | "text" | "done" | "long_text" | "date";

/** The text that declines a question (signal_brief.DECLINE_ANSWER); the server checks it exactly. */
export const DECLINE_ANSWER = "Decline to answer";

/** What kind of answer a wait takes. */
export interface Ask {
  type: AskType;
  /** The labels to pick from; [] unless the type is `choice`. */
  options: string[];
  /** The wait takes `Decline to answer` as an answer too (never on `done`). */
  canDecline: boolean;
}

/** One open wait. */
export interface NeedItem {
  seq: number;
  /** The handle the owner and agents use (`W12`). */
  ref: string;
  at: string | null;
  title: string;
  detail: string;
  /** `urgent`, `high`, `normal` or `low`. */
  priority: string;
  source: string;
  /** Its text came from outside (mail, texts, invites). */
  isUntrusted: boolean;
  /** Null: no inline answer, only Done. */
  ask: Ask | null;
  /** The managed agent that logged it; "" when none. */
  logger: string;
}

export interface NeedsYouData {
  /** Most pressing first, as the brief ranks them; the server cuts the list at 100. */
  items: NeedItem[];
  /** The brief's count of open, awake waits (what Home's tab adds). */
  count: number;
  /** How many items the server cut off. */
  more: number;
  snoozed: { count: number; nextUntil: string | null };
}

export type AnswerOutcomeName = "sent" | "agent_gone" | "daemon_down" | "no_agent" | "applied";

/** What happened to an answer after it closed the wait. */
export interface AnswerReply {
  ref: string;
  outcome: AnswerOutcomeName;
  /** The agent it went to (or was meant for); null when the wait had none. */
  agent: string | null;
  /** Sent while the agent was mid-turn. */
  queued: boolean;
  /** The brief heads-up that says the answer was kept; null when sent or the note failed. */
  noteRef: string | null;
}

/** The reply of Done, Snooze and Undo. */
export interface BulkReply {
  /** The batch's id ("" when the reply has none). */
  op: string;
  changed: string[];
  skipped: string[];
  /** Snooze only: when the waits wake. */
  until: string | null;
}

export type SnoozePreset = "hour" | "morning" | "week";
