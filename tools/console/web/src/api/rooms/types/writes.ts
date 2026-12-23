// What a POST resolves to, the error codes, previews, and what each write adds to `done`
// (rooms contract parts 4.4, 6 and 8).
import type { Iso } from "./common";
import type { HistoryRow } from "./detail";
import type { JoinState } from "./join";

export type RoomsErrorCode =
  | "bad_request"
  | "no_room"
  | "no_invite"
  | "refused"
  | "changed_meanwhile"
  | "conflict"
  | "dialog_busy"
  | "not_shown"
  | "skill_changed"
  | "code_wrong"
  | "code_closed"
  | "unreachable"
  | "already_member"
  | "needs_recovery_code"
  | "bad_recovery_code"
  | "not_built"
  | "daemon_down"
  | "daemon_timeout"
  | "daemon_error"
  | "busy"
  | "not_ready"
  | "skill_taken"
  | "you_blocked";

/**
 * Every POST's result. `T` is what the route adds. `body` is the refusal's or denial's raw
 * JSON, for the few that carry more (`saved` after grants, `review` after a changed skill):
 * untrusted.
 */
export type RoomsResult<T = object> =
  | ({ kind: "done" } & T)
  | { kind: "denied"; timedOut: boolean; words: string; body: Record<string, unknown> }
  | {
      kind: "refused";
      code: RoomsErrorCode;
      words: string;
      fix: string;
      command: string;
      body: Record<string, unknown>;
    };

export interface ActionPreview {
  op: string;
  /** Null: checked later, with the recovery code. */
  allowed: boolean | null;
  reason: string | null;
  needsDialog: boolean;
  title: string;
  /** Whom it is about, in full; shown beside the name. Null when it's about nobody, or the
   * daemon didn't say. */
  fingerprint: string | null;
  lines: string[];
  voids: HistoryRow[];
}

export interface RotatePlan {
  parent: string;
  voids: HistoryRow[];
  rejected: number;
  mustPick: boolean;
  branches: { tip: string; rows: HistoryRow[] }[];
  checkedWith: string[];
  notChecked: string[];
}

export interface CreatedRoom {
  room: string;
  name: string;
  folder: string;
  /** A secret: keep it in the page only. */
  recoveryCode: string;
  /** The recovery public key, for `recovery-saved`; null when only this page holds the code. */
  recoveryKey: string | null;
}

export interface NewCode {
  code: string;
  codeId: string;
  publicPart: string;
  expiresAt: Iso;
}

export interface JoinReply {
  join: JoinState;
  /** join-confirm only: why the report ticks weren't saved; "" when they were. */
  reportWords: string;
}

export interface LeaveReply {
  deleted: boolean;
  /** "" unless some files couldn't be deleted. */
  words: string;
  /** What else leaving changed; null when it couldn't be checked. */
  also: string[] | null;
}
