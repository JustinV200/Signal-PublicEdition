// The join report's fixed words, the typed file list and what one row's Save sends. Pure.
import type { ReportChange, ReportOptIn, ReportTick } from "../../../../../api/rooms";

export const AUTOMATIC =
  "Members always get: the Signal tools you have and which are shared, this PC's specs, your " +
  "Claude plan and how much is left, and the names of your skills and MCP servers.";
export const UNTICKED =
  "Unticked. Members who are online lose it within about a minute; others when they're back. " +
  "They may have read it already.";

export const MAX_PATHS = 64;
export const MAX_SCRIPTS = 64;
export const MAX_INFORMATION = 4000;
export const MAX_SCRIPT_NAME = 80;
export const MAX_SCRIPT_ABOUT = 200;

export interface Script {
  name: string;
  about: string | null;
}

/** The file list being typed and whether its box is open. Never held or shown back. */
export interface FileBox {
  typed: string;
  isChanging: boolean;
}

export const CLOSED_BOX: FileBox = { typed: "", isChanging: false };

export interface ReportDraft {
  on?: boolean;
  information?: string;
  scripts?: Script[];
}

/**
 * The typed paths, one per line, sent as typed but for the quotes `Copy as path` adds; or why
 * the first bad line can't be sent. Line numbers count every line, as the server's do.
 */
export function pathLines(text: string): { paths: string[] } | { error: string } {
  const lines = text.replace(/\r/g, "").replace(/\n+$/, "");
  if (lines === "") return { paths: [] };
  const paths = lines.split("\n").map((line) => line.replace(/^"(.*)"$/, "$1"));
  if (paths.length > MAX_PATHS) return { error: `At most ${MAX_PATHS} files.` };
  for (const [index, path] of paths.entries()) {
    const line = `Line ${index + 1}`;
    if (/^[\\/]{2}/.test(path)) return { error: `${line}: network paths can't be used` };
    // A drive (Windows) or a leading slash (Linux); the server holds it to its own system's.
    if (!/^([A-Za-z]:[\\/]|\/)/.test(path)) return { error: `${line}: a full path is needed` };
  }
  return { paths };
}

const sameScripts = (a: Script[], b: Script[]) => JSON.stringify(a) === JSON.stringify(b);

/** Rows as sent: an empty row is left out, an empty description is null. */
function sentScripts(rows: Script[]): Script[] {
  return rows
    .filter((row) => row.name !== "" || row.about)
    .map((row) => ({ name: row.name, about: row.about || null }));
}

export interface RowPlan {
  isOn: boolean;
  isTouched: boolean;
  /** Whether saving shares something not shared now, so the standing can grey it. */
  isGiving: boolean;
  /** Why the draft can't be saved as it is; null when it can. */
  error: string | null;
  /** What Save sends; null when there's nothing to send. */
  change: ReportChange | null;
}

/** The part's content as edited, or null when it wasn't. Off sends none, so the draft stays. */
function edited(part: ReportTick, saved: ReportOptIn, draft: ReportDraft, typed: string) {
  if (part === "files") {
    const read = pathLines(typed);
    if ("error" in read) return { error: read.error };
    return read.paths.length ? { files: read.paths } : null;
  }
  if (part === "information") {
    const { information } = draft;
    if (information === undefined || information === (saved.information ?? "")) return null;
    return { information };
  }
  if (!draft.scripts) return null;
  const scripts = sentScripts(draft.scripts);
  if (scripts.some((row) => row.name === "")) return { error: "Give every script a name." };
  return sameScripts(scripts, saved.scripts) ? null : { scripts };
}

/** One row's state: its box, and the one change its Save would send. */
export function rowPlan(
  part: ReportTick,
  saved: ReportOptIn,
  draft: ReportDraft,
  typed = "",
): RowPlan {
  const wasOn = saved.ticked.includes(part);
  const isOn = draft.on ?? wasOn;
  const content = isOn ? edited(part, saved, draft, typed) : null;
  const error = content && "error" in content ? (content.error as string) : null;
  const isTouched = isOn !== wasOn || content !== null;
  return {
    isOn,
    isTouched,
    isGiving: isOn && isTouched,
    error,
    change: isTouched && !error ? ({ part, on: isOn, ...content } as ReportChange) : null,
  };
}
