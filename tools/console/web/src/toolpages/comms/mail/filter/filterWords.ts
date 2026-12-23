// The words of the mail filter: the line that says what is shown, each option with its count,
// an account row's right-hand words and the empty sentence. Pure.
import { accountLook } from "../mailWords";
import type { MailAccount } from "../parse";
import type { Direction, MailFilter } from "./filterModel";

const DIRECTION_WORDS: Record<Direction, string> = {
  in: "inbound",
  out: "sent",
  both: "inbound and sent",
};

const DIRECTION_LABELS: readonly (readonly [Direction, string])[] = [
  ["both", "Both"],
  ["in", "Inbound"],
  ["out", "Sent"],
];

/** One select option. */
export interface FilterOption {
  value: string;
  label: string;
}

/** `personal · inbound`, `all accounts · inbound and sent`, `school · sent`. */
export function filterWords(filter: MailFilter): string {
  return `${filter.account ?? "all accounts"} · ${DIRECTION_WORDS[filter.direction]}`;
}

/** An account's count for a direction: new, sent or their sum (null only when both are null). */
export function countFor(account: MailAccount, direction: Direction): number | null {
  if (direction === "in") return account.newCount;
  if (direction === "out") return account.sentCount;
  if (account.newCount === null && account.sentCount === null) return null;
  return (account.newCount ?? 0) + (account.sentCount ?? 0);
}

/** Whether a search for `direction` failed for an ok account. */
export function hasError(account: MailAccount, direction: Direction): boolean {
  const inbound = !!account.searchError && direction !== "out";
  return inbound || (!!account.sentError && direction !== "in");
}

function total(accounts: readonly MailAccount[], direction: Direction): number {
  return accounts.reduce((sum, account) => sum + (countFor(account, direction) ?? 0), 0);
}

/**
 * `All accounts (N)` (value "") then one per account: `personal (N)`, `personal (not read)`
 * when its count is null, or `school (needs sign-in)` (the status word) when it isn't ok.
 * N is the count under `direction`.
 */
export function accountOptions(
  accounts: readonly MailAccount[],
  direction: Direction,
): FilterOption[] {
  const each = accounts.map((account) => {
    const count = countFor(account, direction);
    const word =
      account.status !== "ok"
        ? accountLook(account.status).word
        : count === null
          ? "not read"
          : String(count);
    return { value: account.alias, label: `${account.alias} (${word})` };
  });
  return [{ value: "", label: `All accounts (${total(accounts, direction)})` }, ...each];
}

/** `Both (N)`, `Inbound (N)`, `Sent (N)` over the accounts `account` picks (all when null). */
export function directionOptions(
  accounts: readonly MailAccount[],
  account: string | null,
): FilterOption[] {
  const picked = account === null ? accounts : accounts.filter((a) => a.alias === account);
  return DIRECTION_LABELS.map(([value, label]) => ({
    value,
    label: `${label} (${total(picked, value)})`,
  }));
}

/**
 * The right-hand words of an account row: not ok: its detail; otherwise, for the direction,
 * the search error or `N new` / `nothing new` (in), `N sent` / `nothing sent` (out), or both
 * joined by ` · `.
 */
export function countWords(account: MailAccount, direction: Direction): string {
  if (account.status !== "ok") return account.detail;
  const inbound =
    account.searchError ?? (account.newCount ? `${account.newCount} new` : "nothing new");
  const sent =
    account.sentError ?? (account.sentCount ? `${account.sentCount} sent` : "nothing sent");
  if (direction === "in") return inbound;
  return direction === "out" ? sent : `${inbound} · ${sent}`;
}

/** `No new inbound mail for personal in the last day.` */
export function emptyWords(filter: MailFilter): string {
  const kind = { in: "new inbound", out: "sent", both: "new or sent" }[filter.direction];
  return `No ${kind} mail for ${filter.account ?? "any account"} in the last day.`;
}
