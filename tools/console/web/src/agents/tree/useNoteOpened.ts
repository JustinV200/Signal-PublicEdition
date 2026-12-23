// Tells the daemon the owner opened a manager's view (it moves up the tree), at most once per
// agent every 30 s. Fire and forget: the order is a nicety, so a failure is only logged.
import { useCallback, useRef } from "react";
import { noteOpened } from "../../api";
import type { AgentNode } from "../../api";

/** The least time between two `opened` posts for one agent. */
export const OPENED_DEBOUNCE_MS = 30_000;

/** `note(node)`: reports an open of a manager; main isn't sorted, so it is skipped. */
export function useNoteOpened(): (node: AgentNode) => void {
  const lastSentAt = useRef(new Map<string, number>());
  return useCallback((node) => {
    if (node.role === "main") return;
    const now = Date.now();
    const last = lastSentAt.current.get(node.id);
    if (last !== undefined && now - last < OPENED_DEBOUNCE_MS) return;
    lastSentAt.current.set(node.id, now);
    noteOpened(node.id).catch((error: unknown) => console.warn("Couldn't report an open:", error));
  }, []);
}
