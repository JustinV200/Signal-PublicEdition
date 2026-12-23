// Wire types for the scheduler routes (`/api/scheduler/*`), after `parse.ts` has checked them.
// The Scheduler page's own row shapes are in toolpages/schedule/scheduler/data/types.ts.

export type RunResult = "ran" | "skipped" | "failed" | "missed" | "ok";

/** Where a run reached or started an agent (or a brief): the row's Open link. */
export interface RunLink {
  kind: "agent" | "brief";
  id: string;
  name: string | null;
}

/**
 * The answer to a write. `ok: true` carries the queued request for a run; `ok: false` carries the
 * scheduler's words: `errors` by field key, or one `error`.
 */
export type WriteReply =
  | {
      ok: true;
      request: { requestId: string; queuedAt: string } | null;
      /** The saved or changed item (a save, pause, resume or delete answers it). */
      item: { id: string; name: string } | null;
    }
  | { ok: false; errors: Record<string, string>; error: string };

/** How an event trigger is watched, as the scheduler words it: asked every N minutes, or told as it happens. */
export type Checked = { method: "poll"; minutes: number } | { method: "subscribe" };

/** The answer to a trigger preview: its words, next runs and how it's checked, or the field errors keyed `trigger.<field>`. */
export type PreviewReply =
  | { ok: true; describe: string; nextRuns: string[]; checked: Checked | null }
  | { ok: false; errors: Record<string, string>; error: string };

/** The event a run was fired by: its title, its payload text (null when none) and whether it was cut. */
export interface RunEvent {
  title: string;
  payload: string | null;
  isCut: boolean;
}

/** One mail account the mail tool knows (alias and email only). */
export interface MailAccount {
  alias: string;
  email: string;
}

/** One repo the sessions tool can start a manager in. */
export interface Repo {
  name: string;
  path: string;
}

/** One history record (oldest first as the server sends them). */
export interface HistoryRun {
  at: string;
  itemId: string;
  /** The trigger's words when it ran. */
  trigger: string;
  result: RunResult | null;
  reason: string;
  link: RunLink | null;
  /** What fired it; null for a time slot, Run now, a test run or a missed record. */
  event: RunEvent | null;
}

/** The answer to a setup task write: its own words (`messages`), never field errors. */
export interface SetupTaskReply {
  ok: boolean;
  messages: string[];
}

/** An agent's wait, as the sessions daemon lists it; times are local ISO. */
export interface Wait {
  id: string;
  agent: string;
  what: string;
  since: string | null;
  nextCheck: string | null;
  itemId: string | null;
}

/** The answer to `commands set`: the desktop dialog's outcome. `timedOut` is a refusal that took the whole wait. */
export interface CommandsReply {
  ok: boolean;
  /** The scheduler's words by key: `commands` (the dialog's refusal) or `commands.<name>` (one entry). */
  errors: Record<string, string>;
  error: string;
  timedOut: boolean;
}
