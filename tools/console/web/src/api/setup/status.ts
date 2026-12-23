// GET /api/setup/status (the console's held setup status: no process runs) and
// POST /api/setup/status/refresh (Check again: re-reads one tool or all, then answers).
import { request } from "../client";
import { isDict, stringOr } from "../parseFields";
import { parseHealth } from "./parse";
import type { ToolHealth } from "./types";

const STATUS_PATH = "/api/setup/status";
const REFRESH_PATH = "/api/setup/status/refresh";

/** The held status: each tool's health, when it was read, and whether a re-read is running. */
export interface SetupStatus {
  rows: ToolHealth[];
  /** When the rows were read (ISO); null when never. */
  checkedAt: string | null;
  refreshing: boolean;
  /** Why the last re-read failed (the rows are the older ones); null when it worked. */
  error: string | null;
}

function parseStatus(raw: unknown): SetupStatus {
  const reply = isDict(raw) ? raw : {};
  return {
    rows: parseHealth(reply.rows),
    checkedAt: stringOr(reply.checkedAt, null),
    refreshing: reply.refreshing === true,
    error: stringOr(reply.error, null),
  };
}

/** The held status; throws with the server's words when it has none and can't read one. */
export async function getSetupStatus(): Promise<SetupStatus> {
  return parseStatus(await request(STATUS_PATH));
}

/** Re-reads `tool` (or every tool) now and answers the new status. */
export async function refreshSetupStatus(tool?: string): Promise<SetupStatus> {
  return parseStatus(await request(REFRESH_PATH, tool ? { tool } : {}));
}
