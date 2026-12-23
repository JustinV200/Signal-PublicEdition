// Parses the job hunt provider's JSON (`view`, `advanced`) at the page's boundary. Every field
// is untrusted until it passes a check here; anything odd reads as empty, never as a throw.
// A row without a company is dropped.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

export type RunStateName = "going" | "finished" | "stopped" | "failed" | "none" | "unknown";
const RUN_STATES: readonly RunStateName[] = [
  "going",
  "finished",
  "stopped",
  "failed",
  "none",
  "unknown",
];

/** One row of applications.csv as the provider sends it. */
export interface Application {
  date: string;
  company: string;
  title: string;
  location: string;
  /** Any string the CSV held that starts http(s); the row re-checks it before it links. */
  url: string | null;
  ats: string;
  /** As written: `applied`, `skipped-captcha`, `flagged-<company>`, ... */
  status: string;
  notes: string;
}

/** The page's `view`. */
export interface JobhuntView {
  run: { state: RunStateName; words: string; fix: string | null; at: string | null };
  /** Null when setup's task list couldn't be read (`taskError` says why). */
  task: { state: "on" | "off" | "missing"; isRunning: boolean; nextRun: string | null } | null;
  taskError: string | null;
  /** Only while a run is going. */
  log: { name: string; tail: string[] } | null;
  applications: {
    rows: Application[];
    total: number;
    appliedToday: number;
    last7: Record<string, number>;
    error: string | null;
  };
}

/** One throwaway account: the host, whether sign-up finished and when. Never a password or email. */
export interface Account {
  host: string;
  status: string;
  /** When the entry last changed (ISO), or null. */
  updated: string | null;
}

/** The page's `advanced` data. */
export interface JobhuntAdvancedData {
  accounts: Account[];
  accountsError: string | null;
  applications: { path: string; rows: number };
  paths: { records: string; runbook: string; profile: string; logs: string };
  lastScan: { name: string; at: string; rows: number | null } | null;
  emailed: number;
  isJobsProfilePresent: boolean;
}

function parseApplications(value: unknown): Application[] {
  return dictList(value)
    .filter((row) => typeof row.company === "string" && row.company !== "")
    .map((row) => ({
      date: stringOr(row.date, ""),
      company: stringOr(row.company, ""),
      title: stringOr(row.title, ""),
      location: stringOr(row.location, ""),
      url: stringOr(row.url, null),
      ats: stringOr(row.ats, ""),
      status: stringOr(row.status, ""),
      notes: stringOr(row.notes, ""),
    }));
}

function parseTask(value: unknown): JobhuntView["task"] {
  if (!isDict(value)) return null;
  const state = value.state === "on" || value.state === "off" ? value.state : "missing";
  return { state, isRunning: value.running === true, nextRun: stringOr(value.next_run, null) };
}

function parseLast7(value: unknown): Record<string, number> {
  if (!isDict(value)) return {};
  const counts: Record<string, number> = {};
  for (const [kind, n] of Object.entries(value)) {
    const count = numberOrNull(n);
    if (count !== null && count > 0) counts[kind] = count;
  }
  return counts;
}

function parseLog(value: unknown): JobhuntView["log"] {
  if (!isDict(value) || typeof value.name !== "string") return null;
  const tail = Array.isArray(value.tail) ? value.tail : [];
  return {
    name: value.name,
    tail: tail.filter((line): line is string => typeof line === "string"),
  };
}

/** The `view` JSON; null when it isn't the expected object. */
export function parseJobhuntView(raw: unknown): JobhuntView | null {
  if (!isDict(raw) || !isDict(raw.run)) return null;
  const run = raw.run;
  const apps = isDict(raw.applications) ? raw.applications : {};
  const rows = parseApplications(apps.rows);
  return {
    run: {
      state: RUN_STATES.find((s) => s === run.state) ?? "unknown",
      words: stringOr(run.words, ""),
      fix: stringOr(run.fix, null),
      at: stringOr(run.at, null),
    },
    task: parseTask(raw.task),
    taskError: stringOr(raw.task_error, null),
    log: parseLog(raw.log),
    applications: {
      rows,
      total: numberOrNull(apps.total) ?? rows.length,
      appliedToday: numberOrNull(apps.applied_today) ?? 0,
      last7: parseLast7(apps.last7),
      error: stringOr(apps.error, null),
    },
  };
}

/** The `advanced` JSON; null when it isn't an object. */
export function parseJobhuntAdvanced(raw: unknown): JobhuntAdvancedData | null {
  if (!isDict(raw)) return null;
  const apps = isDict(raw.applications) ? raw.applications : {};
  const paths = isDict(raw.paths) ? raw.paths : {};
  const scan =
    isDict(raw.last_scan) && typeof raw.last_scan.name === "string" ? raw.last_scan : null;
  return {
    accounts: dictList(raw.accounts)
      .filter((a) => typeof a.host === "string")
      .map((a) => ({
        host: stringOr(a.host, ""),
        status: stringOr(a.status, ""),
        updated: stringOr(a.updated, null),
      })),
    accountsError: stringOr(raw.accounts_error, null),
    applications: { path: stringOr(apps.path, ""), rows: numberOrNull(apps.rows) ?? 0 },
    paths: {
      records: stringOr(paths.records, ""),
      runbook: stringOr(paths.runbook, ""),
      profile: stringOr(paths.profile, ""),
      logs: stringOr(paths.logs, ""),
    },
    lastScan: scan && {
      name: stringOr(scan.name, ""),
      at: stringOr(scan.at, ""),
      rows: numberOrNull(scan.rows),
    },
    emailed: numberOrNull(raw.emailed) ?? 0,
    isJobsProfilePresent: raw.jobs_profile_present === true,
  };
}
