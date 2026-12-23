// Parses the analysis chamber provider's JSON (`view`, `advanced`) and the run route's
// `status <id>` JSON at the page's boundary. Every field is untrusted until it passes a
// check here; a row without a run id is dropped, any other odd field reads as empty.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** One run's list row, as the provider serves it. */
export interface Run {
  runId: string;
  question: string;
  /** `plan`, `collect`, `analyse`, `critique` or `report` (anything else shows no current phase). */
  phase: string;
  /** `awaiting_approval`, `queued`, `running`, `done`, `failed` or `cancelled`. */
  status: string;
  /** Percent done; null for a run with none yet. */
  percent: number | null;
  queuePosition: number | null;
  /** Kept personal: never published. */
  personal: boolean;
  updatedAt: string | null;
  /** The error of a failed run; null when none or not failed. */
  lastError: string | null;
}

/** One output file of a finished run. */
export interface RunOutput {
  name: string;
  /** Absolute path; shown as text, never a link. */
  path: string;
}

/** What `analysis-chamber status <id>` says (the Details block). */
export interface RunStatus {
  createdAt: string | null;
  sourcesCount: number;
  /** `html` and so on; null before the owner's report format is chosen. */
  reportFormat: string | null;
  outputs: RunOutput[];
  runFolder: string | null;
  lastError: string | null;
  /** Main can publish the run's report (a `publish` entry came with the status). */
  isPublishable: boolean;
}

/** The chamber page's `advanced` data. */
export interface ChamberAdvancedData {
  logDir: string;
}

/** The `view` JSON as runs, in the order served (newest first); [] when it isn't the expected object. */
export function parseRuns(raw: unknown): Run[] {
  if (!isDict(raw)) return [];
  return dictList(raw.runs)
    .filter((row) => typeof row.run_id === "string" && row.run_id !== "")
    .map((row) => ({
      runId: stringOr(row.run_id, ""),
      question: stringOr(row.question, ""),
      phase: stringOr(row.phase, ""),
      status: stringOr(row.status, ""),
      percent: numberOrNull(row.percent),
      queuePosition: numberOrNull(row.queue_position),
      personal: row.personal === true,
      updatedAt: stringOr(row.updated_at, null),
      lastError: stringOr(row.last_error, null),
    }));
}

/** The run route's JSON; null when it isn't an object. */
export function parseRunStatus(raw: unknown): RunStatus | null {
  if (!isDict(raw)) return null;
  const outputs = isDict(raw.outputs) ? raw.outputs : {};
  return {
    createdAt: stringOr(raw.created_at, null),
    sourcesCount: numberOrNull(raw.sources_count) ?? 0,
    reportFormat: stringOr(raw.report_format, null),
    outputs: Object.entries(outputs)
      .filter((entry): entry is [string, string] => typeof entry[1] === "string")
      .map(([name, path]) => ({ name, path })),
    runFolder: stringOr(raw.run_dir, null),
    lastError: stringOr(raw.last_error, null),
    isPublishable: isDict(raw.publish),
  };
}

/** The `advanced` JSON; null when there is none (not read yet, or not an object). */
export function parseChamberAdvanced(raw: unknown): ChamberAdvancedData | null {
  if (!isDict(raw)) return null;
  return { logDir: stringOr(raw.log_dir, "") };
}
