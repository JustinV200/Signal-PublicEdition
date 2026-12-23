// The tool page's requests: GET /api/tools/<tool>/page (any of its parts), and
// the page's POSTs (save settings, check again, chat) plus two generic ones a
// group's own routes use. All local-door routes; none runs on the phone.
import { request, requestFile } from "../client";
import {
  parseChatId,
  parseChoiceList,
  parsePageRead,
  parsePart,
  parseSaveResult,
  parseStatusData,
} from "./parse";
import type {
  ChoiceList,
  PagePart,
  PagePartName,
  PageRead,
  SettingsSaveResult,
  StatusData,
} from "./types";

const toolPath = (tool: string) => `/api/tools/${encodeURIComponent(tool)}`;

/** GET page: the asked parts (all five when `parts` is left out); `before` pages the activity back. */
export async function getToolPage(
  tool: string,
  parts?: readonly PagePartName[],
  before?: string,
): Promise<PageRead> {
  const query = new URLSearchParams();
  if (parts) query.set("parts", parts.join(","));
  if (before) query.set("before", before);
  const suffix = query.size > 0 ? `?${query}` : "";
  return parsePageRead(await request(`${toolPath(tool)}/page${suffix}`));
}

/** POST settings: saves `values` (id to text) in one setup call; throws with the server's words when refused whole. */
export async function saveToolSettings(
  tool: string,
  values: Readonly<Record<string, string>>,
): Promise<SettingsSaveResult> {
  return parseSaveResult(await request(`${toolPath(tool)}/settings`, { values }));
}

/** GET choices: the live list behind a settings Select, as a page part (a failed read is data). */
export async function getToolChoices(tool: string, source: string): Promise<PagePart<ChoiceList>> {
  const path = `${toolPath(tool)}/choices?source=${encodeURIComponent(source)}`;
  return parsePart(await request(path), parseChoiceList);
}

/** POST check: a fresh status read (the server's cache is skipped). */
export async function checkTool(tool: string): Promise<PagePart<StatusData>> {
  return parsePart(await request(`${toolPath(tool)}/check`, {}), parseStatusData);
}

/** POST chat: sends `text` to Main tagged with this page; resolves with the message's id. */
export async function sendToolChat(tool: string, text: string): Promise<{ id: string }> {
  return { id: parseChatId(await request(`${toolPath(tool)}/chat`, { text })) };
}

/** POST to a group's own route (e.g. the chamber's cancel); throws with the server's words. */
export async function postToolAction(path: string, body: unknown): Promise<unknown> {
  return request(path, body);
}

/** POST `file`'s raw bytes to a group's own route (e.g. a job hunt attachment); throws with the server's words. */
export async function postToolFile(path: string, file: File): Promise<unknown> {
  return requestFile(path, file);
}

/** GET a group's own route (e.g. one run's status); throws with the server's words. */
export async function getToolJson(path: string): Promise<unknown> {
  return request(path);
}
