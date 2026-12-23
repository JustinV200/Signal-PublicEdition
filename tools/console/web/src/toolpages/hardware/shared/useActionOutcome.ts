// The outcome beside one group of a hardware page's buttons, with Dismiss and Retry
// (ds6 spec 0). Reads the store's action rows through `outcomeFor`; Retry sends the same
// action and args again through the caller's `request`, so the confirm rule applies again.
import { useCallback, useMemo, useState } from "react";
import type { ActionArgs, ActionName } from "../../../api";
import { useStore } from "../../../state";
import { outcomeFor } from "./outcomeFor";
import type { ActionOrigin, Outcome } from "./outcomeFor";

export interface ActionOutcomeControls {
  outcome: Outcome | null;
  dismiss: () => void;
  retry: () => void;
}

/**
 * @param pageActions Every action the page runs.
 * @param isSlot Whether an action belongs to this slot.
 * @param request Runs an action (the confirm rule's path, or the sender's when it never asks).
 */
export function useActionOutcome(
  pageActions: ReadonlySet<ActionName>,
  isSlot: (origin: ActionOrigin) => boolean,
  request: (action: ActionName, args?: ActionArgs) => void,
): ActionOutcomeControls {
  const { state } = useStore();
  const [dismissedId, setDismissedId] = useState<string | null>(null);
  const outcome = useMemo(
    () => outcomeFor(state.messages, pageActions, isSlot, dismissedId),
    [state.messages, pageActions, isSlot, dismissedId],
  );
  const dismiss = useCallback(() => setDismissedId(outcome?.rowId ?? null), [outcome]);
  const retry = useCallback(() => {
    if (!outcome) return;
    setDismissedId(outcome.rowId);
    request(outcome.origin.action, outcome.origin.args);
  }, [outcome, request]);
  return { outcome, dismiss, retry };
}
