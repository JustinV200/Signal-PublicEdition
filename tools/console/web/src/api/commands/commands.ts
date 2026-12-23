// The composer's slash commands: GET /api/agent/commands (the rows the Skills
// list and the `/` menu show) and POST /api/agent/command (run one). The server
// (c03) decides what each row is and refuses what can't run, in words.
import { request } from "../client";
import { dictList, isDict, stringOr } from "../parseFields";

export type CommandKind = "session" | "prompt" | "skill";

const KINDS: readonly string[] = ["session", "prompt", "skill"];

/** One row of GET /api/agent/commands. Skill-only fields are null / true on other rows. */
export interface CommandRow {
  name: string;
  description: string;
  /** One plain sentence on what the skill does (skills only; "" elsewhere). */
  summary: string;
  /** True when `summary` is the description's first sentence, not a written line (skills only). */
  summaryFromDescription: boolean;
  kind: CommandKind;
  supported: boolean;
  /** Why it can't run; "" when it can. */
  reason: string;
  aliases: string[];
  /** `repo`, `user` or `plugin <id>` on skills. */
  source: string | null;
  /** The skill's folder: what a POST's `source` must equal. */
  path: string | null;
  /** False when another skill, command or alias has the name. */
  unique: boolean;
}

export interface CommandRequest {
  agent: string;
  /** Without the slash. */
  name: string;
  args: string;
  /** The picked skill's path; sent only when a pick is bound. */
  source?: string;
}

/** `text`: a session command ran or was answered. `sent`: a skill or prompt was framed to main. */
export type CommandOutcome = { kind: "text"; text: string } | { kind: "sent"; id: string };

function isKind(value: unknown): value is CommandKind {
  return typeof value === "string" && KINDS.includes(value);
}

/** The usable rows of the reply: a row without a name, a known kind, or (skills) a path is dropped. */
export function parseCommandRows(raw: unknown): CommandRow[] {
  const rows: CommandRow[] = [];
  for (const row of dictList(isDict(raw) ? raw.commands : null)) {
    const name = stringOr(row.name, "");
    const path = stringOr(row.path, null);
    if (!name || !isKind(row.kind)) continue;
    if (row.kind === "skill" && path === null) continue;
    rows.push({
      name,
      description: stringOr(row.description, ""),
      summary: stringOr(row.summary, ""),
      summaryFromDescription: row.summaryFromDescription === true,
      kind: row.kind,
      supported: row.supported === true,
      reason: stringOr(row.reason, ""),
      aliases: Array.isArray(row.aliases)
        ? row.aliases.filter((alias): alias is string => typeof alias === "string")
        : [],
      source: stringOr(row.source, null),
      path,
      unique: row.unique !== false,
    });
  }
  return rows;
}

/** Tells a readout (`text`) from a framed send (`id`); throws on any other reply. */
export function parseCommandOutcome(raw: unknown): CommandOutcome {
  if (isDict(raw)) {
    if (typeof raw.text === "string") return { kind: "text", text: raw.text };
    if (typeof raw.id === "string") return { kind: "sent", id: raw.id };
  }
  throw new Error("/api/agent/command: unexpected reply");
}

/** GET /api/agent/commands: the agent's session commands, prompt commands and skills. */
export async function getCommands(agent: string): Promise<CommandRow[]> {
  return parseCommandRows(await request(`/api/agent/commands?agent=${encodeURIComponent(agent)}`));
}

/** POST /api/agent/command. A refusal throws with the server's words. */
export async function runCommand(body: CommandRequest): Promise<CommandOutcome> {
  return parseCommandOutcome(await request("/api/agent/command", body));
}
