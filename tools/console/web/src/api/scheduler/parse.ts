// Checks the scheduler routes' JSON at the boundary: every field is untrusted until it passes
// here, and nothing throws (a field that can't be read takes a safe value, a record that has no
// time or id is dropped).
import { dictList, isDict, stringOr } from "../parseFields";
import type {
  Checked,
  CommandsReply,
  HistoryRun,
  MailAccount,
  Repo,
  PreviewReply,
  RunEvent,
  RunLink,
  RunResult,
  SetupTaskReply,
  Wait,
  WriteReply,
} from "./types";

const RESULTS: ReadonlySet<string> = new Set(["ran", "skipped", "failed", "missed", "ok"]);
const NO_WORDS = "the scheduler refused it without saying why";

/** A run's result, or null for anything not in the scheduler's set. */
export function parseResult(value: unknown): RunResult | null {
  return typeof value === "string" && RESULTS.has(value) ? (value as RunResult) : null;
}

/** A run's link, or null when it has no known kind or no id. */
export function parseLink(value: unknown): RunLink | null {
  if (!isDict(value) || typeof value.id !== "string") return null;
  if (value.kind !== "agent" && value.kind !== "brief") return null;
  return { kind: value.kind, id: value.id, name: stringOr(value.name, null) };
}

/** How an event is checked, or null for anything but a subscribe or a poll with a whole-number beat. */
export function parseChecked(value: unknown): Checked | null {
  if (!isDict(value)) return null;
  if (value.method === "subscribe") return { method: "subscribe" };
  const minutes = value.minutes;
  if (
    value.method === "poll" &&
    typeof minutes === "number" &&
    Number.isInteger(minutes) &&
    minutes > 0
  )
    return { method: "poll", minutes };
  return null;
}

/** A run's fired event, or null when it isn't a dict with a text title. */
export function parseRunEvent(value: unknown): RunEvent | null {
  if (!isDict(value) || typeof value.title !== "string") return null;
  return {
    title: value.title,
    payload: stringOr(value.payload, null),
    isCut: value.cut === true,
  };
}

/** `{accounts: [...]}` from the mail-accounts route; a row without a text alias is dropped. */
export function parseMailAccounts(raw: unknown): MailAccount[] {
  const rows = isDict(raw) ? dictList(raw.accounts) : [];
  return rows.flatMap((row) =>
    typeof row.alias === "string" ? [{ alias: row.alias, email: stringOr(row.email, "") }] : [],
  );
}

/** `{repos: [...]}` from the repos route; a row without a text name is dropped. */
export function parseRepos(raw: unknown): Repo[] {
  const rows = isDict(raw) ? dictList(raw.repos) : [];
  return rows.flatMap((row) =>
    typeof row.name === "string" ? [{ name: row.name, path: stringOr(row.path, "") }] : [],
  );
}

function parseErrors(value: unknown): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!isDict(value)) return errors;
  for (const [key, words] of Object.entries(value)) {
    if (typeof words === "string") errors[key] = words;
  }
  return errors;
}

function parseRequest(value: unknown): { requestId: string; queuedAt: string } | null {
  if (!isDict(value) || typeof value.request_id !== "string") return null;
  return { requestId: value.request_id, queuedAt: stringOr(value.queued_at, "") };
}

function parseItemRef(value: unknown): { id: string; name: string } | null {
  if (!isDict(value) || typeof value.id !== "string") return null;
  return { id: value.id, name: stringOr(value.name, "") };
}

/** A refusal's words from `{ok: false, errors | error}`; an unreadable reply says so. */
function refusal(raw: unknown): { errors: Record<string, string>; error: string } {
  if (!isDict(raw)) return { errors: {}, error: NO_WORDS };
  const errors = parseErrors(raw.errors);
  const error = stringOr(raw.error, "");
  return { errors, error: error || (Object.keys(errors).length ? "" : NO_WORDS) };
}

/** The reply of a write: `{ok: true, ...}` or `{ok: false, errors | error}`. */
export function parseWriteReply(raw: unknown): WriteReply {
  if (isDict(raw) && raw.ok === true)
    return { ok: true, request: parseRequest(raw.request), item: parseItemRef(raw.item) };
  return { ok: false, ...refusal(raw) };
}

/** The reply of a trigger preview: `describe` and up to three `next_runs`, or the field errors. */
export function parsePreview(raw: unknown): PreviewReply {
  if (!isDict(raw) || raw.ok !== true) return { ok: false, ...refusal(raw) };
  const runs = Array.isArray(raw.next_runs) ? raw.next_runs : [];
  return {
    ok: true,
    describe: stringOr(raw.describe, ""),
    nextRuns: runs.filter((run): run is string => typeof run === "string"),
    checked: parseChecked(raw.checked),
  };
}

/** `history`'s runs in the order sent (oldest first); a record without a time is dropped. */
export function parseHistory(raw: unknown): HistoryRun[] {
  const runs = isDict(raw) ? dictList(raw.runs) : [];
  return runs.flatMap((run) =>
    typeof run.at === "string"
      ? [
          {
            at: run.at,
            itemId: stringOr(run.item_id, ""),
            trigger: stringOr(run.trigger, ""),
            result: parseResult(run.result),
            reason: stringOr(run.reason, ""),
            link: parseLink(run.link),
            event: parseRunEvent(run.event),
          },
        ]
      : [],
  );
}

/** The daemon's waits; one without an id is dropped. */
export function parseWaits(raw: unknown): Wait[] {
  const waits = isDict(raw) ? dictList(raw.waits) : [];
  return waits.flatMap((wait) =>
    typeof wait.id === "string"
      ? [
          {
            id: wait.id,
            agent: stringOr(wait.agent, ""),
            what: stringOr(wait.what, ""),
            since: stringOr(wait.since, null),
            nextCheck: stringOr(wait.next_check, null),
            itemId: stringOr(wait.item_id, null),
          },
        ]
      : [],
  );
}

/** The reply of a setup task write: `{ok, messages}`; a bad shape reads `{ok: false, messages: []}`. */
export function parseSetupTaskReply(raw: unknown): SetupTaskReply {
  if (!isDict(raw) || raw.ok !== true) return { ok: false, messages: [] };
  const messages = Array.isArray(raw.messages) ? raw.messages : [];
  return { ok: true, messages: messages.filter((m): m is string => typeof m === "string") };
}

/** The reply of `commands set`: ok, or the refusal's words, plus whether the desktop never answered. */
export function parseCommandsReply(raw: unknown): CommandsReply {
  const timedOut = isDict(raw) && raw.timed_out === true;
  if (isDict(raw) && raw.ok === true) return { ok: true, errors: {}, error: "", timedOut };
  return { ok: false, ...refusal(raw), timedOut };
}
