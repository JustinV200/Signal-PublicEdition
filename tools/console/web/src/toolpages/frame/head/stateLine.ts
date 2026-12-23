// The state line under a page's h1 (ds3 frame spec 3.1), as data: a mark, a bold
// word and the check's words. Before the first status read the shell's own D5
// state already says `Not set up` or `Off`; else it reads `checking…`. After a
// read it is the same mark, word and words Settings > Tools shows for the tool
// (`toolItem`), so the page and Settings always agree.
import type { ToolHealth } from "../../../api";
import type { MarkShape } from "../../../ui";
import { OFF_WORDS, toolItem } from "../../../views/setup";
import type { ToolPageState } from "../..";
import { stampWords } from "./stampWords";

export interface StateLine {
  /** A ui Mark shape; null while the page is still checking. */
  mark: MarkShape | null;
  /** The bold word (`Active`, `Down`, ...); "" while checking. */
  word: string;
  /** The check's words after it. */
  words: string;
}

const CHECKING: StateLine = { mark: null, word: "", words: "checking…" };

/**
 * The state line for a tool.
 *
 * @param state The shell's D5 state for the tool.
 * @param row The tool's check row from the status read; null before one.
 */
export function stateLineOf(state: ToolPageState, row: ToolHealth | null): StateLine {
  if (!state.setUp) return { mark: "ring", word: "Not set up", words: "" };
  if (!state.active) return { mark: "square", word: "Off", words: OFF_WORDS };
  if (!row) return CHECKING;
  const { look, words } = toolItem(row);
  return { mark: look.mark, word: look.label, words: stampWords(words) };
}
