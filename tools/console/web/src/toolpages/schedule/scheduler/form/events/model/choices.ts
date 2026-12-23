// The id-and-name lists the event selects offer: agents, set-up tools and other schedules.
// Built from the store's data by the page and passed down as props. Pure.
import type { AgentTree } from "../../../../../../api/agents/types";
import type { ToolSwitchRow } from "../../../../../../api/tools/switches";
import { displayName } from "../../../data/rowWords";
import type { ListRow } from "../../../data/types";

export interface Choice {
  id: string;
  name: string;
}

/** The managers (tree order) and the set-up tools (by name). */
export function eventChoices(
  tree: AgentTree | null,
  tools: readonly ToolSwitchRow[] | null,
): { agents: Choice[]; tools: Choice[] } {
  return {
    agents: (tree?.managers ?? []).map(({ id, name }) => ({ id, name })),
    tools: (tools ?? [])
      .filter((tool) => tool.setUp)
      .map(({ id, name }) => ({ id, name }))
      .sort((a, b) => a.name.localeCompare(b.name)),
  };
}

/** The scheduler rows that have an item, except the one being edited (a chain can't follow itself). */
export function scheduleChoices(rows: readonly ListRow[], editingId: string | null): Choice[] {
  return rows.flatMap((row) =>
    row.kind === "row" && row.itemId !== null && row.itemId !== editingId
      ? [{ id: row.itemId, name: displayName(row) }]
      : [],
  );
}
