// Parses the Vault provider's JSON (`view`, `advanced`) at the page's boundary. It reads only the
// keys the provider documents (names, ids, hosts, policy words, times, counts); anything else is
// ignored, and anything odd reads as empty, never as a throw. There is no username, hint,
// password or sealed field to read: the provider never sends one.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";
import { stringList } from "../shared";

/** A login's newest fill, from the audit log. */
export interface LastFill {
  at: string;
  /** `filled`, `denied`, `origin_mismatch`, ... */
  result: string;
  host: string | null;
  /** True when the policy skipped the Allow dialog. */
  isAuto: boolean;
}

/** One login. */
export interface Login {
  id: string;
  name: string;
  /** Hosts only. */
  origins: string[];
  /** True for policy `never` (fills without the dialog). */
  isNeverConfirm: boolean;
  lastFill: LastFill | null;
}

/** The page's `view`. */
export interface VaultView {
  logins: Login[];
  fillsToday: number;
  refusedToday: number;
}

/** The page's `advanced` data. */
export interface VaultAdvancedData {
  store: { path: string; modified: string | null };
  audit: { path: string; lines: number | null };
  /** `hello`, `passphrase` or null. */
  unlock: string | null;
  logins: number;
  neverConfirm: number;
}

function parseLastFill(value: unknown): LastFill | null {
  if (!isDict(value) || typeof value.at !== "string") return null;
  return {
    at: value.at,
    result: stringOr(value.result, ""),
    host: stringOr(value.host, null),
    isAuto: value.is_auto === true,
  };
}

/** The `view` JSON; null when it isn't the expected object. */
export function parseVaultView(raw: unknown): VaultView | null {
  if (!isDict(raw) || !Array.isArray(raw.logins)) return null;
  return {
    logins: dictList(raw.logins)
      .filter((row) => typeof row.id === "string" && row.id !== "")
      .map((row) => ({
        id: stringOr(row.id, ""),
        name: stringOr(row.name, ""),
        origins: stringList(row.origins),
        isNeverConfirm: row.confirm === "never",
        lastFill: parseLastFill(row.last_fill),
      })),
    fillsToday: numberOrNull(raw.fills_today) ?? 0,
    refusedToday: numberOrNull(raw.refused_today) ?? 0,
  };
}

/** The `advanced` JSON; null when it isn't an object. */
export function parseVaultAdvanced(raw: unknown): VaultAdvancedData | null {
  if (!isDict(raw)) return null;
  const store = isDict(raw.store) ? raw.store : {};
  const audit = isDict(raw.audit) ? raw.audit : {};
  return {
    store: { path: stringOr(store.path, ""), modified: stringOr(store.modified, null) },
    audit: { path: stringOr(audit.path, ""), lines: numberOrNull(audit.lines) },
    unlock: stringOr(raw.unlock, null),
    logins: numberOrNull(raw.logins) ?? 0,
    neverConfirm: numberOrNull(raw.never_confirm) ?? 0,
  };
}
