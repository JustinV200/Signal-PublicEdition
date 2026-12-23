// Approve's state for the review screen (ds2 3.3): the review on screen and how the last
// Approve went. It approves only the digest of the review on screen, and after a `changed`
// reply (a fresh review) nothing until the owner marks that review read, and then a moment.
// Nothing is pressed either until the files on screen have been drawn for a moment.
import { useCallback, useEffect, useRef, useState } from "react";
import { approveSkill } from "../../api";
import type { Review } from "../../api";
import { applyApproveResult, readAndHold, releaseLater, sendApproval } from "./reviewModel";
import type { ApproveView } from "./reviewModel";

/** How long the installed line shows before the list comes back. */
export const INSTALLED_LINGER_MS = 2000;

/**
 * The view, its `approve`, `read` and `drawn` actions (`drawn`: the files are on screen now);
 * `onInstalled` runs after the linger.
 */
export function useApprove(initial: Review, onInstalled: () => void) {
  const [view, setView] = useState<ApproveView>({
    review: initial,
    status: { kind: "idle" },
    changed: null,
    wasDigest: null,
    isUnread: false,
    isHeld: true,
  });
  const isMounted = useRef(true);
  const timer = useRef<number | undefined>(undefined);

  const hold = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
      window.clearTimeout(timer.current);
      clearTimeout(hold.current);
    };
  }, []);

  const approve = useCallback(async () => {
    const sent = sendApproval(view, approveSkill);
    // Nothing to send for an incomplete review, or one not read yet.
    if (!sent) return;
    setView((current) => ({ ...current, status: { kind: "waiting" } }));
    let next: (current: ApproveView) => ApproveView;
    try {
      const result = await sent;
      next = (current) => applyApproveResult(current, result);
      if (result.kind === "installed" && isMounted.current) {
        timer.current = window.setTimeout(onInstalled, INSTALLED_LINGER_MS);
      }
    } catch (failure) {
      const words = failure instanceof Error ? failure.message : String(failure);
      next = (current) => ({
        ...current,
        status: { kind: "failed", line: `Not installed: ${words}` },
      });
    }
    if (isMounted.current) setView(next);
  }, [onInstalled, view]);

  const read = useCallback(() => {
    clearTimeout(hold.current);
    hold.current = readAndHold(setView);
  }, []);

  const drawn = useCallback(() => {
    clearTimeout(hold.current);
    hold.current = releaseLater(setView);
  }, []);

  return { view, approve, read, drawn };
}
