// The scheduler's routes (`console/server/routes/scheduler/`), typed. All are local-door only
// (the phone has none). A write answers 200 with the scheduler's own JSON, so a refusal is an
// `ok: false` reply (`parseWriteReply`), not a throw; a request that fails outright (the server
// down, a 502 from a CLI that printed nothing) throws with the server's words.
import { request } from "../client";
import {
  parseCommandsReply,
  parseHistory,
  parseMailAccounts,
  parseRepos,
  parsePreview,
  parseSetupTaskReply,
  parseWaits,
  parseWriteReply,
} from "./parse";
import type {
  CommandsReply,
  HistoryRun,
  MailAccount,
  Repo,
  PreviewReply,
  SetupTaskReply,
  Wait,
  WriteReply,
} from "./types";

/** The verbs that act on one saved item by id. */
export type ScheduleVerb = "pause" | "resume" | "delete" | "run";
/** The verbs a contract tool's own schedules take. */
export type ToolAction = "pause" | "resume" | "run" | "remove";

/** GET /api/scheduler/history: an item's runs, oldest first (`item` may be `test:<request id>`). */
export async function getHistory(item: string, limit: number): Promise<HistoryRun[]> {
  const query = `item=${encodeURIComponent(item)}&limit=${limit}`;
  return parseHistory(await request(`/api/scheduler/history?${query}`));
}

/**
 * POST /api/scheduler/<verb>: pause, resume, delete or queue a run of the item `id`. `label` is
 * the row's words (its name, else its trigger words) for the activity row, which never shows an id.
 */
export async function writeSchedule(
  verb: ScheduleVerb,
  id: string,
  label: string,
): Promise<WriteReply> {
  return parseWriteReply(await request(`/api/scheduler/${verb}`, { id, label }));
}

/** POST /api/scheduler/preview: a trigger's words and next three runs, or its field errors. */
export async function previewTrigger(trigger: Record<string, unknown>): Promise<PreviewReply> {
  return parsePreview(await request("/api/scheduler/preview", { trigger }));
}

/** What a save sends: `id` only to change that item; `summary` is the words for the activity row. */
export interface SaveArgs {
  id?: string;
  item: Record<string, unknown>;
  summary: string;
}

/** POST /api/scheduler/save: add (no `id`) or edit. The server forces the owner and creator. */
export async function saveSchedule(args: SaveArgs): Promise<WriteReply> {
  return parseWriteReply(await request("/api/scheduler/save", args));
}

/** POST /api/scheduler/test-run: queues one run of an unsaved item; its `request` names the run. */
export async function testRunSchedule(item: Record<string, unknown>): Promise<WriteReply> {
  return parseWriteReply(await request("/api/scheduler/test-run", { item }));
}

/** GET /api/scheduler/mail-accounts: the mail tool's accounts (alias and email). Throws with the server's words. */
export async function getMailAccounts(): Promise<MailAccount[]> {
  return parseMailAccounts(await request("/api/scheduler/mail-accounts"));
}

/** GET /api/scheduler/repos: the repos a manager can start in (name and path). Throws with the server's words. */
export async function getRepos(): Promise<Repo[]> {
  return parseRepos(await request("/api/scheduler/repos"));
}

/** GET /api/scheduler/waits: every agent's open waits, for Home's tree. */
export async function getWaits(): Promise<Wait[]> {
  return parseWaits(await request("/api/scheduler/waits"));
}

/** POST /api/scheduler/wait/cancel: ends a wait. Resolves when it has; throws with the server's words. */
export async function cancelWait(id: string): Promise<void> {
  await request("/api/scheduler/wait/cancel", { id });
}

/** POST /api/scheduler/tool-action: pause, resume, run or remove one of a tool's own schedules. Throws on a refusal. */
export async function runToolAction(tool: string, id: string, action: ToolAction): Promise<void> {
  await request("/api/scheduler/tool-action", { tool, id, action });
}

/** POST /api/scheduler/tool-set: change a tool schedule's time and/or its action's options. Throws with the tool's words. */
export async function setToolSchedule(
  tool: string,
  id: string,
  change: { when?: string; options?: Record<string, string | number | boolean> },
): Promise<void> {
  await request("/api/scheduler/tool-set", { tool, id, ...change });
}

/** POST /api/scheduler/setup-task: pause, resume or remove one of setup's tasks. Throws with the words of a refusal. */
export async function setupTaskAction(
  tool: string,
  action: "pause" | "resume" | "remove",
): Promise<SetupTaskReply> {
  return parseSetupTaskReply(await request("/api/scheduler/setup-task", { tool, action }));
}

/** POST /api/scheduler/setup-task/set: change a setup task's time (`07:00,19:00` or `10min`). Throws on a refusal. */
export async function setSetupWhen(tool: string, when: string): Promise<SetupTaskReply> {
  return parseSetupTaskReply(await request("/api/scheduler/setup-task/set", { tool, when }));
}

/** POST /api/scheduler/wait/edit: change a wait's words and/or trigger. Throws with the server's words. */
export async function editWait(
  id: string,
  change: { what?: string; trigger?: Record<string, unknown> },
): Promise<void> {
  await request("/api/scheduler/wait/edit", { id, ...change });
}

/** GET /api/scheduler/commands: the allowed commands and their approval, unparsed (the page parses). */
export async function getCommands(): Promise<unknown> {
  return request("/api/scheduler/commands");
}

/**
 * POST /api/scheduler/commands: replaces the allowed commands. The desktop asks the owner and the
 * call waits for the answer (up to about 2 minutes); a refusal is an `ok: false` reply.
 */
export async function setCommands(
  commands: Record<string, readonly string[]>,
): Promise<CommandsReply> {
  return parseCommandsReply(await request("/api/scheduler/commands", { commands }));
}
