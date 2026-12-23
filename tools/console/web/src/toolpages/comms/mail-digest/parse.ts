// Parses the mail digest provider's JSON (`view`, `advanced`) at the page's boundary. Every
// field is untrusted until it passes a check here; an account without an alias is dropped,
// any other odd field reads as empty. The owed-announcement sentences may hold email words:
// they only ever render as text.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** One account's window. */
export interface DigestAccount {
  alias: string;
  /** When the account is digested up to; null when unknown. */
  searchedUntil: string | null;
  /** Its last run's search failed or hit the cap, so the next run reads from here. */
  isBehind: boolean;
}

/** An announcement a run couldn't speak (the hub was down). */
export interface OwedAnnouncement {
  sentence: string;
  firstSeen: string | null;
}

/** The digest page's view. */
export interface DigestData {
  hasState: boolean;
  /**
   * When the last run ended: its end line in the log once the state was saved after it, else
   * the state file's change time; null with no state.
   */
  endedAt: string | null;
  /** Consecutive failed runs; 0 after a run that worked. */
  failures: number;
  costUsd: string | null;
  /** When the going run started (its log line, or Run now's press); null when none is going. */
  runningSince: string | null;
  /** The going run is the one Run now started (not the scheduled one). */
  isRunningFromPage: boolean;
  accounts: DigestAccount[];
  needsReview: string[];
  pending: OwedAnnouncement[];
  digestEmailAt: string | null;
  /** The schedule's `HH:MM` run times. */
  runTimes: string[];
}

/** The digest page's `advanced` data. */
export interface DigestAdvancedData {
  stateFile: string;
  logFile: string;
  promptFile: string;
  digestEmail: { path: string; builtAt: string | null };
  announcedKeys: number;
  isCheckerConfigured: boolean;
  logTail: string[];
}

function strings(raw: unknown): string[] {
  return Array.isArray(raw) ? raw.filter((item): item is string => typeof item === "string") : [];
}

/** The `view` JSON; an empty "no run yet" view when it isn't the expected object. */
export function parseDigest(raw: unknown): DigestData {
  const view = isDict(raw) ? raw : {};
  const last = isDict(view.last_run) ? view.last_run : {};
  return {
    hasState: view.has_state === true,
    endedAt: stringOr(last.ended_at, null),
    failures: numberOrNull(last.failures) ?? 0,
    costUsd: stringOr(last.cost_usd, null),
    runningSince: stringOr(view.running_since, null),
    isRunningFromPage: view.running_from_page === true,
    accounts: dictList(view.accounts)
      .filter((row) => typeof row.alias === "string" && row.alias !== "")
      .map((row) => ({
        alias: stringOr(row.alias, ""),
        searchedUntil: stringOr(row.searched_until, null),
        isBehind: row.behind === true,
      })),
    needsReview: strings(view.needs_review),
    pending: dictList(view.pending).map((row) => ({
      sentence: stringOr(row.sentence, ""),
      firstSeen: stringOr(row.first_seen, null),
    })),
    digestEmailAt: stringOr(view.digest_email_at, null),
    runTimes: strings(view.run_times),
  };
}

/** The `advanced` JSON; null when there is none (not read yet, or not an object). */
export function parseDigestAdvanced(raw: unknown): DigestAdvancedData | null {
  if (!isDict(raw)) return null;
  const email = isDict(raw.digest_email) ? raw.digest_email : {};
  return {
    stateFile: stringOr(raw.state_file, ""),
    logFile: stringOr(raw.log_file, ""),
    promptFile: stringOr(raw.prompt_file, ""),
    digestEmail: { path: stringOr(email.path, ""), builtAt: stringOr(email.built_at, null) },
    announcedKeys: numberOrNull(raw.announced_keys) ?? 0,
    isCheckerConfigured: raw.checker_configured === true,
    logTail: strings(raw.log_tail),
  };
}
