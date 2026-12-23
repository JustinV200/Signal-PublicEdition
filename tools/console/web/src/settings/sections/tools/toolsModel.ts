// Pure words and rules of Settings > Tools (ds1 5.1): which tabs are hidden, and what the
// list's header and body say for each state of the read. Tested alone.
import type { ToolHealth, ToolSwitchRow } from "../../../api";
import { healthCounts } from "../../../views/setup";

/** Tools whose tab is hidden but whose page exists: set up, with a page, and not (Active and Show tab). */
export function hiddenTabTools(
  rows: readonly ToolSwitchRow[],
  hasPage: (tool: string) => boolean,
): string[] {
  return rows
    .filter((row) => row.setUp && hasPage(row.id) && !(row.active && row.showTab))
    .map((row) => row.id);
}

/**
 * The header's words and the body's one line for the list's state (ds1 5.1 "States of the
 * list"). With rows already read, a failed or running re-read keeps them and only the header
 * speaks.
 */
export function toolsListWords(input: {
  rows: readonly ToolHealth[] | null;
  loading: boolean;
  error: string | null;
  /** `checked 40s ago`, shown after the counts; null for none. */
  age?: string | null;
}): { meta: string; bodyLine: string | null } {
  const { rows, loading, error, age } = input;
  if (!rows) {
    if (loading) return { meta: "checking…", bodyLine: "Reading setup status…" };
    return error
      ? { meta: `Not updating: ${error}`, bodyLine: `Can't read setup status: ${error}` }
      : { meta: "", bodyLine: null };
  }
  if (loading) return { meta: "checking…", bodyLine: null };
  const counts = healthCounts(rows);
  return {
    meta: error ? `Not updating: ${error}` : age ? `${counts} · ${age}` : counts,
    bodyLine: null,
  };
}
