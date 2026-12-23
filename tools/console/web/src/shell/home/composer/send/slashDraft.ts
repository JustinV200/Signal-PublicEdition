// Reading the draft as a command: what the box holds after a pick, which skill
// a pick bound, the message Send hands on and the body it posts. Pure; the hooks
// around it do the I/O.
import type { CommandRequest, CommandRow } from "../../../../api";
import type { CommandMessage, ComposerMessage } from "../seam";

export interface SlashDraft {
  name: string;
  args: string;
}

/** A picked skill and where else its name lives. */
export interface Binding {
  name: string;
  path: string;
  source: string;
  unique: boolean;
  /** Where else a skill of this name lives; empty when the clash is with a command. */
  otherSources: string[];
}

/** The row picked from a list and the line shown above the box for it. */
export interface Picked {
  row: CommandRow;
  line: string | null;
}

const COMMAND_PATTERN = /^\/([^\s/]+)(?:\s+([\s\S]*))?$/;
const COMMAND_WORD = /^\/\S*\s*$/;

/** `/name` or `/name args` as a command; null for plain text, `// note` or `/etc/hosts`. */
export function parseSlashDraft(text: string): SlashDraft | null {
  const match = COMMAND_PATTERN.exec(text.trim());
  return match ? { name: match[1], args: (match[2] ?? "").trim() } : null;
}

/**
 * The box after picking `name`: replaces a lone `/word` or a leading `/name`, else goes in
 * front of what was typed.
 */
export function draftAfterPick(draft: string, name: string): string {
  if (!draft.trim() || COMMAND_WORD.test(draft)) return `/${name} `;
  const typed = parseSlashDraft(draft);
  if (typed?.name === name) return `/${name} ${typed.args}`;
  return `/${name} ${draft.trimStart()}`;
}

/** The binding for a picked skill row; null for anything but a skill. */
export function bindingFor(row: CommandRow, rows: CommandRow[]): Binding | null {
  if (row.kind !== "skill" || row.path === null || row.source === null) return null;
  const otherSources = rows
    .filter((other) => other.kind === "skill" && other.name === row.name && other.path !== row.path)
    .flatMap((other) => (other.source === null ? [] : [other.source]));
  return { name: row.name, path: row.path, source: row.source, unique: row.unique, otherSources };
}

/** True while the box still names the row that was picked. */
export function isPickLive(draft: string, picked: Picked | null): boolean {
  return picked !== null && parseSlashDraft(draft)?.name === picked.row.name;
}

/** The draft as a message; a command carries the picked row only while its name is unchanged. */
export function draftMessage(text: string, picked: Picked | null, stop: boolean): ComposerMessage {
  const parsed = parseSlashDraft(text);
  if (!parsed) return { kind: "text", text, stop };
  const row = picked && isPickLive(text, picked) ? picked.row : null;
  return { kind: "command", text, ...parsed, row };
}

/** The POST body for a command; a picked skill's folder goes along as `source`. */
export function commandRequest(message: CommandMessage, agent: string): CommandRequest {
  const { name, args, row } = message;
  const request: CommandRequest = { agent, name, args };
  if (row?.kind === "skill" && row.path !== null && row.source !== null) request.source = row.path;
  return request;
}
