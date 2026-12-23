// The mail page's filter as data (account and direction): what a stored value means, which
// messages and activity rows pass. Pure; no storage here (see filterStore.ts).
import type { ActivityFilterRow } from "../../..";
import type { MailAccount, MailMessage } from "../parse";

/** Which way a message went: received, sent, or both. */
export type Direction = "in" | "out" | "both";

/** The page's two choices. */
export interface MailFilter {
  /** An account alias; null for all accounts. */
  account: string | null;
  direction: Direction;
}

/** No filtering. */
export const ALL_MAIL: MailFilter = { account: null, direction: "both" };

const MAX_ALIAS_CHARS = 80;
const DIRECTIONS: readonly Direction[] = ["in", "out", "both"];

/** A stored value as a filter; anything odd reads as ALL_MAIL's choice for that half. */
export function parseMailFilter(raw: unknown): MailFilter {
  if (typeof raw !== "object" || raw === null) return ALL_MAIL;
  const { account, direction } = raw as Record<string, unknown>;
  const isAlias =
    typeof account === "string" && account !== "" && account.length <= MAX_ALIAS_CHARS;
  return {
    account: isAlias ? account : null,
    direction: DIRECTIONS.find((known) => known === direction) ?? "both",
  };
}

/**
 * `filter`, or a copy with account null when its account is no longer in `accounts`. An empty
 * `accounts` (not read yet, or the read failed) keeps `filter`. The same object when nothing
 * changes, so an effect can compare by identity.
 */
export function effectiveFilter(filter: MailFilter, accounts: readonly MailAccount[]): MailFilter {
  if (filter.account === null || accounts.length === 0) return filter;
  if (accounts.some((account) => account.alias === filter.account)) return filter;
  return { ...filter, account: null };
}

/** Whether a message's direction passes. */
export function matchesDirection(message: MailMessage, direction: Direction): boolean {
  return direction === "both" || message.direction === direction;
}

/**
 * Whether an activity row passes: its `account` tag equals the filter's account (or the filter
 * has none) and its `direction` tag equals the filter's (or it is both). A row without tags
 * passes only when the filter picks no account and both directions.
 */
export function keepActivityRow(filter: MailFilter, row: ActivityFilterRow): boolean {
  const accountOk = filter.account === null || row.tags?.account === filter.account;
  const directionOk = filter.direction === "both" || row.tags?.direction === filter.direction;
  return accountOk && directionOk;
}
