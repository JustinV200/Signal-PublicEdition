// A subagent's transcript (GET /api/agents/{agent}/subagents/{sub}/transcript, local door only):
// the page types, the parser that checks the daemon's page, and `getTranscript`. Everything in a
// transcript is untrusted text (it can hold whatever the subagent read), so the parser keeps
// strings only, drops unknown entry kinds and strips control and direction-override characters;
// the page shows it as plain text and never as HTML.
import { request } from "../client";
import { dictList, isDict, numberOrNull, stringOr } from "../parseFields";
import type { Dict } from "../parseFields";

export type TranscriptEntry =
  | { kind: "prompt" | "text"; text: string; at: string; offset: number }
  | {
      kind: "tool_call";
      name: string;
      toolUseId: string;
      input: string;
      at: string;
      offset: number;
    }
  | {
      kind: "tool_result";
      toolUseId: string;
      text: string;
      isError: boolean;
      at: string;
      offset: number;
    };

/** One page: `start`/`end` are byte offsets into the log; `size` is the whole log. */
export interface TranscriptPage {
  found: boolean;
  /** The subagent's kind and description (the head's words). */
  kind: string;
  description: string;
  finished: boolean;
  size: number;
  start: number;
  end: number;
  hasEarlier: boolean;
  prompt: TranscriptEntry | null;
  entries: TranscriptEntry[];
}

/** Which part to read: the page after `after` (a page's end) or before `before` (its start). */
export interface TranscriptAt {
  after?: number;
  before?: number;
}

// C0 controls except tab and newline, DEL, C1 controls, and the bidi overrides and isolates
// (they can make text read backwards or hide what follows).
const UNSAFE_CHARS = /[\x00-\x08\x0b-\x1f\x7f-\x9f‪-‮⁦-⁩]/g;

/** Text with the characters that could scramble or hide the page removed. */
export function cleanText(value: unknown): string {
  return stringOr(value, "").replace(UNSAFE_CHARS, "");
}

/** One entry, or null for a kind this page doesn't know. */
function parseEntry(raw: Dict): TranscriptEntry | null {
  const base = { at: stringOr(raw.at, ""), offset: numberOrNull(raw.offset) ?? 0 };
  switch (raw.kind) {
    case "prompt":
    case "text":
      return { kind: raw.kind, text: cleanText(raw.text), ...base };
    case "tool_call":
      return {
        kind: "tool_call",
        name: cleanText(raw.name),
        toolUseId: cleanText(raw.tool_use_id),
        input: cleanText(raw.input),
        ...base,
      };
    case "tool_result":
      return {
        kind: "tool_result",
        toolUseId: cleanText(raw.tool_use_id),
        text: cleanText(raw.text),
        isError: raw.is_error === true,
        ...base,
      };
    default:
      return null;
  }
}

/** The daemon's page as the page uses it; throws when the reply isn't an object. */
export function parseTranscript(value: unknown): TranscriptPage {
  if (!isDict(value)) throw new Error("the transcript reply was empty");
  const prompt = isDict(value.prompt) ? parseEntry(value.prompt) : null;
  return {
    found: value.found === true,
    kind: cleanText(value.kind),
    description: cleanText(value.description),
    finished: value.finished === true,
    size: numberOrNull(value.size) ?? 0,
    start: numberOrNull(value.start) ?? 0,
    end: numberOrNull(value.end) ?? 0,
    hasEarlier: value.has_earlier === true,
    prompt,
    entries: dictList(value.entries).flatMap((raw) => parseEntry(raw) ?? []),
  };
}

/** Reads one page: the newest with no `at`. Throws on a failed call (a 401 is `UnauthorizedError`). */
export async function getTranscript(
  agent: string,
  sub: string,
  at: TranscriptAt = {},
): Promise<TranscriptPage> {
  const query =
    at.after !== undefined
      ? `?after=${at.after}`
      : at.before !== undefined
        ? `?before=${at.before}`
        : "";
  const path = `/api/agents/${encodeURIComponent(agent)}/subagents/${encodeURIComponent(sub)}/transcript`;
  return parseTranscript(await request(path + query));
}
