// Finding a manager row's Pin and Close buttons in the DOM, for the keys that press them
// (Alt+P, Delete) and for returning focus to Pin after a pin moves the row to another group.
// The buttons are named `Pin <name>` / `Unpin <name>` and `Close <name>` (aria-label).

/** The manager rows' list item for this agent, or null. */
function rowOf(root: ParentNode, agentId: string): Element | null {
  return root.querySelector(`li[data-agent-id="${CSS.escape(agentId)}"]`);
}

/** The Pin or Unpin button of a manager's row, or null. */
export function findPinButton(root: ParentNode, agentId: string): HTMLButtonElement | null {
  return (
    rowOf(root, agentId)?.querySelector<HTMLButtonElement>(
      'button[aria-label^="Pin "], button[aria-label^="Unpin "]',
    ) ?? null
  );
}

/** The Close button of a manager's row, or null (it is hidden while its confirm is open). */
export function findCloseButton(root: ParentNode, agentId: string): HTMLButtonElement | null {
  return (
    rowOf(root, agentId)?.querySelector<HTMLButtonElement>('button[aria-label^="Close "]') ?? null
  );
}

/** The manager id of the row an event happened in; null outside a manager row. */
export function agentIdOf(target: EventTarget | null): string | null {
  if (!(target instanceof Element)) return null;
  return target.closest("li[data-agent-id]")?.getAttribute("data-agent-id") ?? null;
}
