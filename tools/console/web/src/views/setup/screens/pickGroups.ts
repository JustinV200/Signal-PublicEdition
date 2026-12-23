// Pick tools' grouping and words: the registry's groups in a fixed order (a
// tool with no known group goes under Extras; works for any rows with a
// `group`, so Settings' Tools list groups its health rows the same way), and
// the Save button's label in the singular for one pick.

/** The Pick page's groups, in the order they show. */
export const PICK_GROUPS = ["Core", "Everyday", "Hardware", "Extras"] as const;
const FALLBACK_GROUP = "Extras";

/** Each group that has a tool, with its tools in registry order. */
export function groupTools<T extends { group: string }>(
  items: readonly T[],
): { name: string; tools: T[] }[] {
  const groupOf = (item: T) =>
    (PICK_GROUPS as readonly string[]).includes(item.group) ? item.group : FALLBACK_GROUP;
  return PICK_GROUPS.map((name) => ({
    name,
    tools: items.filter((item) => groupOf(item) === name),
  })).filter((group) => group.tools.length > 0);
}

/** "Save 1 pick and install", "Save 3 picks and install". */
export function saveLabel(count: number): string {
  return `Save ${count} ${count === 1 ? "pick" : "picks"} and install`;
}
