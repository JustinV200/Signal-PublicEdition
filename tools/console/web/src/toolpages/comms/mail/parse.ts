// Parses the mail provider's JSON (`view`, `advanced`) at the page's boundary. Every field
// is untrusted until it passes a check here; an account without an alias is dropped, any
// other odd field reads as empty. The strings are email text: they only ever render as text.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** One message from the last day: when, which way, who (a display name, never an address) and what. */
export interface MailMessage {
  date: string;
  /** `in` for new mail received, `out` for mail sent. */
  direction: "in" | "out";
  fromName: string;
  /** Who a sent message went to (`Dana Reyes and 1 more`); "" for received mail. */
  toName: string;
  subject: string;
}

/** One account's row. */
export interface MailAccount {
  alias: string;
  email: string;
  /** `ok`, `needs re-auth`, `offline` or `error` (anything else shows as its own word). */
  status: string;
  detail: string;
  /** New mail in the last day; null when the account wasn't searched. */
  newCount: number | null;
  messages: MailMessage[];
  /** Why the search failed for an `ok` account; null when it didn't. */
  searchError: string | null;
  /** Mail sent in the last day; null when the account wasn't searched. */
  sentCount: number | null;
  /** Why the sent search failed for an `ok` account; null when it didn't. */
  sentError: string | null;
}

/** The mail page's view. */
export interface MailData {
  readAt: string | null;
  accounts: MailAccount[];
}

/** The mail page's `advanced` data. */
export interface MailAdvancedData {
  accountsSaved: number;
  accountsDir: string;
  clientFile: { path: string; isPresent: boolean };
  downloads: { path: string; files: number };
  isSendConfirmed: boolean;
}

function parseMessages(raw: unknown): MailMessage[] {
  return dictList(raw).map((row) => ({
    date: stringOr(row.date, ""),
    direction: row.direction === "out" ? ("out" as const) : ("in" as const),
    fromName: stringOr(row.from_name, ""),
    toName: stringOr(row.to_name, ""),
    subject: stringOr(row.subject, ""),
  }));
}

/** The `view` JSON; an empty list of accounts when it isn't the expected object. */
export function parseMail(raw: unknown): MailData {
  if (!isDict(raw)) return { readAt: null, accounts: [] };
  const accounts = dictList(raw.accounts)
    .filter((row) => typeof row.alias === "string" && row.alias !== "")
    .map((row) => ({
      alias: stringOr(row.alias, ""),
      email: stringOr(row.email, ""),
      status: stringOr(row.status, ""),
      detail: stringOr(row.detail, ""),
      newCount: numberOrNull(row.new_count),
      messages: parseMessages(row.messages),
      searchError: stringOr(row.search_error, null),
      sentCount: numberOrNull(row.sent_count),
      sentError: stringOr(row.sent_error, null),
    }));
  return { readAt: stringOr(raw.read_at, null), accounts };
}

/** The `advanced` JSON; null when there is none (not read yet, or not an object). */
export function parseMailAdvanced(raw: unknown): MailAdvancedData | null {
  if (!isDict(raw)) return null;
  const client = isDict(raw.client_file) ? raw.client_file : {};
  const downloads = isDict(raw.downloads) ? raw.downloads : {};
  return {
    accountsSaved: numberOrNull(raw.accounts_saved) ?? 0,
    accountsDir: stringOr(raw.accounts_dir, ""),
    clientFile: { path: stringOr(client.path, ""), isPresent: client.present === true },
    downloads: { path: stringOr(downloads.path, ""), files: numberOrNull(downloads.files) ?? 0 },
    // On unless the provider says it is off: the safe reading of a missing field.
    isSendConfirmed: raw.send_confirm !== false,
  };
}
