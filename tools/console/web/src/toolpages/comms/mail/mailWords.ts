// The words and marks of the mail page (ds4 comms spec 1): an account status as a word and a
// shape, the tab words and the summary line. Pure.
import type { MarkShape } from "../../../ui";
import { clockOf } from "../shared";
import type { MailAccount, MailData } from "./parse";

/** A status as the word and the mark that carry it. */
export interface AccountLook {
  shape: MarkShape;
  word: string;
}

const NEEDS_SIGN_IN = "needs re-auth";

const LOOKS: Record<string, AccountLook> = {
  ok: { shape: "disc", word: "ok" },
  [NEEDS_SIGN_IN]: { shape: "diamond", word: "needs sign-in" },
  offline: { shape: "ring", word: "offline" },
  error: { shape: "cross", word: "error" },
};

/** An alias the sign-in command may name: the provider's own rule (never a flag or a shell mark). */
const SAFE_ALIAS = /^[A-Za-z0-9][A-Za-z0-9._@+-]{0,63}$/;

/** An account status's word and mark; an unknown status reads as its own word with a cross. */
export function accountLook(status: string): AccountLook {
  return LOOKS[status] ?? { shape: "cross", word: status || "unknown" };
}

/** Whether the account needs a browser sign-in again. */
export function needsSignIn(account: MailAccount): boolean {
  return account.status === NEEDS_SIGN_IN;
}

/** The command that signs `alias` in again; "" when the alias isn't one a command may name. */
export function signInCommand(alias: string): string {
  return SAFE_ALIAS.test(alias)
    ? `uv run --project tools/mail --frozen --no-sync mail add ${alias}`
    : "";
}

/** All accounts' new mail added up (an account that wasn't searched counts none). */
export function totalNew(view: MailData): number {
  return view.accounts.reduce((sum, account) => sum + (account.newCount ?? 0), 0);
}

/** All accounts' mail sent in the last day added up (an account that wasn't searched counts none). */
export function totalSent(view: MailData): number {
  return view.accounts.reduce((sum, account) => sum + (account.sentCount ?? 0), 0);
}

/** The tab's words: accounts needing sign-in beat the new count; "" for nothing. */
export function mailTabWords(view: MailData): string {
  const signIns = view.accounts.filter(needsSignIn).length;
  if (signIns > 0) return `${signIns} needs sign-in`;
  const fresh = totalNew(view);
  return fresh > 0 ? `${fresh} new` : "";
}

/** The sheet's summary line. */
export function mailSummary(view: MailData): string {
  const okCount = view.accounts.filter((account) => account.status === "ok").length;
  const read = view.readAt ? clockOf(view.readAt) : "";
  return [
    `${totalNew(view)} new and ${totalSent(view)} sent in the last day`,
    `${okCount} of ${view.accounts.length} accounts ok`,
    "new means unread, in the inbox, under a day old",
    ...(read ? [`read ${read}`] : []),
  ].join(" · ");
}
