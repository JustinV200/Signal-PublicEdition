// Which action outcome a hardware page shows beside its buttons (ds6 spec 0). Pure.
// An outcome is the newest action this page sent (a local origin, so a reload starts
// clean) among the page's own actions; it stays until dismissed, until the page's next
// action replaces it, or until the caller stops matching its slot (a board row).
import type { ActionName } from "../../../api";
import { actionProgress } from "../../../state";
import type { LocalMessage, Origin } from "../../../state";

/** An origin that is an action (what `isSlot` and Retry read). */
export type ActionOrigin = Extract<Origin, { kind: "action" }>;

/** What `ActionOutcome` draws. */
export interface Outcome {
  /** Stable across the id swap of a send, so Dismiss keeps hold of it. */
  rowId: string;
  status: "done" | "failed";
  /** The runner's result (done, maybe empty) or the failure's words. */
  words: string;
  origin: ActionOrigin;
}

/**
 * The outcome to show for one slot, or null.
 *
 * @param messages The store's rows, oldest first.
 * @param pageActions Every action the page can run (the newest of them is this page's last).
 * @param isSlot Whether an action belongs to this slot (a button group).
 * @param dismissedId The `rowId` the reader dismissed, if any.
 */
export function outcomeFor(
  messages: readonly LocalMessage[],
  pageActions: ReadonlySet<ActionName>,
  isSlot: (origin: ActionOrigin) => boolean,
  dismissedId: string | null,
): Outcome | null {
  const last = messages.findLast(
    (message) => message.origin?.kind === "action" && pageActions.has(message.origin.action),
  );
  const origin = last?.origin;
  if (!last || origin?.kind !== "action" || !isSlot(origin)) return null;
  const progress = actionProgress(last);
  if (progress !== "done" && progress !== "failed") return null;
  const rowId = last.localId ?? last.id;
  if (rowId === dismissedId) return null;
  const words = progress === "done" ? (last.result ?? "") : (last.error ?? "no reason given");
  return { rowId, status: progress, words, origin };
}
