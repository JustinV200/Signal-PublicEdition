// Marks the shown agent's new messages read while its chat is on screen (the conversation head
// calls it, so Home, the classic chat and the phone all do). Waits READ_DEBOUNCE_MS so a reply
// landing while you watch is read at once but a flick past isn't, one request at a time, and
// only while the page is visible: a hidden tab hasn't been seen. Reading never moves a row.
import { useEffect, useRef } from "react";
import { markRead } from "../api";
import type { AgentNode } from "../api";
import { usePageVisible } from "../ui";

/** How long an unread agent has to stay shown before it is marked read. */
export const READ_DEBOUNCE_MS = 1000;

/** What the owner is looking at: the shown agent, its unread count, and whether the page shows. */
interface Shown {
  agentId: string | null;
  unread: number;
  isVisible: boolean;
}

/**
 * Starts the debounce for one look. Nothing starts when no agent is shown, nothing is unread or
 * the page is hidden.
 *
 * @param inFlight Set while a read request runs; a timer that fires meanwhile does nothing.
 * @param mark The request (`markRead`).
 * @returns Cancels the timer; null when none started.
 */
export function scheduleMarkRead(
  { agentId, unread, isVisible }: Shown,
  inFlight: { current: boolean },
  mark: (agent: string) => Promise<void>,
): (() => void) | null {
  if (agentId === null || unread === 0 || !isVisible) return null;
  const timer = setTimeout(() => {
    // shortcut: a reply arriving during a slow request waits for the next tree change.
    if (inFlight.current) return;
    inFlight.current = true;
    mark(agentId)
      .catch((error: unknown) => console.warn("Couldn't mark messages read:", error))
      .finally(() => {
        inFlight.current = false;
      });
  }, READ_DEBOUNCE_MS);
  return () => clearTimeout(timer);
}

/** @param node The agent whose chat is shown; null before the tree arrives. */
export function useMarkShownRead(node: AgentNode | null): void {
  const isVisible = usePageVisible();
  const inFlight = useRef(false);
  const agentId = node?.id ?? null;
  const unread = node?.unread ?? 0;
  // Re-runs when a new message lands (unread changes) or the page comes back into view.
  useEffect(
    () => scheduleMarkRead({ agentId, unread, isVisible }, inFlight, markRead) ?? undefined,
    [agentId, unread, isVisible],
  );
}
