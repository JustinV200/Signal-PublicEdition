// The two seams of the composer, types only: where Send goes (`ComposerTarget`)
// and what the lists show (`CommandSource`). Home's are built in `home/`; a
// room passes its own.
import type { CommandRow } from "../../../api";
import type { MenuGroup } from "./items/menuItems";

/** A draft that isn't a command. `stop` is Stop & send. */
export interface TextMessage {
  kind: "text";
  text: string;
  stop: boolean;
}

/** A draft that reads `/name args`. */
export interface CommandMessage {
  kind: "command";
  /** The whole trimmed draft. */
  text: string;
  /** Without the slash. */
  name: string;
  args: string;
  /** The row picked from a list or the which-one choice; null when only typed. */
  row: CommandRow | null;
}

export type ComposerMessage = TextMessage | CommandMessage;

/** `kept`: not sent, the draft stays; `words` is the refusal, null when the owner cancelled. */
export type SendOutcome = { kind: "sent" } | { kind: "kept"; words: string | null };

/** Where Send goes, and the words about it. */
export interface ComposerTarget {
  /** Used in `message to <name>` and `<name> is working: ...`. */
  name: string;
  /** Without the `/` hint, e.g. `Message Website project…`. */
  placeholder: string;
  /** What that hint says `/` is for, where it isn't `skills and commands`. */
  slashOffers?: string;
  /** Shows Stop & send and the "Send queues this" words. */
  isWorking: boolean;
  /** Why nothing can be sent now; null when it can. */
  offReason: string | null;
  /** A private job's box: no Skills button, and what is sent isn't kept for Up/Down recall. */
  isPrivate?: boolean;
  /**
   * Which kept box this is, one per room and tab (also use it as `Composer`'s React `key`);
   * null for Home's own box. Home names one only for a private job.
   */
  draftKey: string | null;
  /** The id of words outside the composer that describe the box, e.g. who Send reaches. */
  describedBy?: string;
  /**
   * A promise shows Send as pending. A throw means the send failed: draft kept, Retry shown.
   * A room's promise must always settle, because the box stays locked until it does, even
   * across room switches: a request needs a timeout, and a question that closes or unmounts
   * unanswered resolves `{ kind: "kept", words: null }`.
   */
  send(message: ComposerMessage): SendOutcome | Promise<SendOutcome>;
  /** The owner typed in the box. */
  typed?(): void;
  /** The box lost focus. */
  stopped?(): void;
}

/** One answer to "which `/name` did you mean?". */
export interface CommandChoice {
  label: string;
  row: CommandRow;
}

/** What the Skills list, the `/` menu and the `/model` list are built from. */
export interface CommandSource {
  status: "loading" | "error" | "ready";
  error: string | null;
  /** Called each time a list opens, and by Try again. */
  reload(): void;
  /** The groups in order; `query` is what follows the `/`, "" for the Skills picker. */
  groups(list: "skills" | "slash", query: string): MenuGroup[];
  /** What the `/model ` list offers. */
  models: { names: string[]; current: string | null };
  /** The line above the box while a picked row's name is still in it; null for none. */
  pickedLine(row: CommandRow): string | null;
  /** Rows an unbound `/name` could mean; two or more make the composer ask which. */
  choicesFor(name: string): CommandChoice[];
}
