// The Updates card's status in words, each led by a ui Mark shape so the state
// never rests on colour alone, and the quiet note
// about saving local edits. Pure: the card and its test read the same words.
import type { UpdatesPayload } from "../../../../api";
import { formatClock } from "../../../../time";
import type { MarkShape } from "../../../../ui";

/** Clashing paths named in the status line before it says `…`. */
const CLASH_SHOWN = 3;

/** The status line's mark and words. */
export interface UpdateLook {
  mark: MarkShape;
  words: string;
}

/** `1 new commit`, `5 new commits`. */
function commitWords(count: number): string {
  return `${count} new commit${count === 1 ? "" : "s"}`;
}

/** `2 files clash: a, b`; the first few paths, then `…`. */
function clashWords(paths: readonly string[]): string {
  const noun = paths.length === 1 ? "file clashes" : "files clash";
  const shown = paths.slice(0, CLASH_SHOWN).join(", ");
  return `${paths.length} ${noun}: ${shown}${paths.length > CLASH_SHOWN ? ", …" : ""}`;
}

/** The status in words: `Up to date · checked 14:02`, `Update available · 5 new commits`, and so on. */
export function updateLook(updates: UpdatesPayload): UpdateLook {
  const { state, behind, conflicts, checkedAt, message } = updates;
  switch (state) {
    case "up_to_date":
      return {
        mark: "check",
        words: checkedAt ? `Up to date · checked ${formatClock(checkedAt)}` : "Up to date",
      };
    case "available":
      return { mark: "triangle", words: `Update available · ${commitWords(behind)}` };
    case "needs_claude":
      return {
        mark: "half",
        words: `Needs Claude · ${conflicts.length ? clashWords(conflicts) : message || "the update needs a hand"}`,
      };
    case "blocked":
    case "error":
      return { mark: "cross", words: `Can't check · ${message || "no reason given"}` };
    case "unknown":
      return { mark: "dashedRing", words: "Not checked yet" };
  }
}

/** The quiet line under the status while the update will commit the owner's edits first; null otherwise. */
export function savesEditsNote(updates: UpdatesPayload): string | null {
  return updates.dirty && updates.state === "available"
    ? "Your edits will be saved in a commit first."
    : null;
}
