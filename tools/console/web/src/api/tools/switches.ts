// Settings > Tools' switches: GET and POST /api/tools/switches. GET lists each switchable
// tool's state (set up, Active, Show tab, needs, dependents, the switches it has); POST
// flips Active (the server runs `setup active`, then reloads the agents) or Show tab.
import { request } from "../client";
import { dictList, isDict, stringOr } from "../parseFields";

const SWITCHES_PATH = "/api/tools/switches";

export type SwitchName = "active" | "showTab";
const SWITCH_NAMES: readonly SwitchName[] = ["active", "showTab"];

/** One tool's row of GET /api/tools/switches. */
export interface ToolSwitchRow {
  id: string;
  name: string;
  /** setup's one-line description of the tool; "" when it has none. */
  description?: string;
  setUp: boolean;
  active: boolean;
  showTab: boolean;
  /** Tools it needs (turning it on turns these on too). */
  needs: string[];
  /** Active tools that need it (turning it off stops these too, after a say). */
  dependents: string[];
  /** Which switches it has; sessions has only showTab, contextmeter only active. */
  switches: SwitchName[];
}

/** What a flip asks for. */
export interface ToolSwitchRequest {
  tool: string;
  active?: boolean;
  showTab?: boolean;
  /** Active on: also turn on what it needs (the CLI refuses without it). */
  withNeeds?: boolean;
  /** Active off: also turn off the tools that need it. */
  withDependents?: boolean;
}

/** What POST answers. */
export interface ToolSwitchResult {
  active: boolean;
  showTab: boolean;
  /** The tools `setup active` switched, the asked one first. */
  switched: string[];
  /** False when the agents couldn't be reloaded (the switch still happened). */
  reloaded: boolean;
  reloadError: string;
  /** The rows of the tools it changed (the asked one first), so the page needn't re-read. */
  rows: ToolSwitchRow[];
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
}

/** The rows of a GET reply; a row without a string id is dropped. */
export function parseToolSwitches(raw: unknown): ToolSwitchRow[] {
  const rows = isDict(raw) ? dictList(raw.tools) : [];
  return rows
    .filter((row): row is typeof row & { id: string } => typeof row.id === "string")
    .map((row) => ({
      id: row.id,
      name: stringOr(row.name, row.id),
      description: stringOr(row.description, ""),
      setUp: row.setUp === true,
      active: row.active !== false,
      showTab: row.showTab === true,
      needs: strings(row.needs),
      dependents: strings(row.dependents),
      switches: SWITCH_NAMES.filter((name) => strings(row.switches).includes(name)),
    }));
}

/** Rows saved as JSON (the tab row's localStorage copy); a bad value gives []. */
export function parseToolSwitchRows(raw: unknown): ToolSwitchRow[] {
  return parseToolSwitches({ tools: raw });
}

/** GET /api/tools/switches. */
export async function getToolSwitches(): Promise<ToolSwitchRow[]> {
  return parseToolSwitches(await request(SWITCHES_PATH));
}

/** POST /api/tools/switches; throws with the server's words when it refuses. */
export async function setToolSwitch(body: ToolSwitchRequest): Promise<ToolSwitchResult> {
  const raw = await request(SWITCHES_PATH, body);
  const reply = isDict(raw) ? raw : {};
  const reload = isDict(reply.reload) ? reply.reload : null;
  return {
    active: reply.active !== false,
    showTab: reply.showTab === true,
    switched: strings(reply.switched),
    reloaded: reload === null || reload.ok === true,
    reloadError: stringOr(reload?.error, ""),
    rows: parseToolSwitchRows(reply.rows),
  };
}
