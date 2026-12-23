// A write's result, or the wait for the desktop dialog, on one line.
import { Button, Mark } from "../../ui";
import type { MarkShape } from "../../ui";
import look from "../look/look.module.css";
import { FixLines } from "../parts/FixLines";
import type { Outcome } from "./outcomeOf";
import type { RoomAction } from "./useRoomAction";

const SHAPES: Record<Outcome["kind"], MarkShape> = {
  done: "check",
  denied: "square",
  failed: "cross",
};

interface ActionLineProps {
  action: RoomAction;
  /** The route opens the desktop dialog. */
  usesDialog?: boolean;
  onRetry?: () => void;
}

/** `usesDialog` says, while pending, that nothing happens until Allow. */
export function ActionLine({ action, usesDialog = false, onRetry }: ActionLineProps) {
  const { isPending, outcome, lineRef } = action;
  if (isPending) {
    return usesDialog ? (
      <p className={look.line} role="status">
        Nothing changes until you click Allow there.
      </p>
    ) : null;
  }
  if (!outcome) return null;
  const isFailed = outcome.kind === "failed";
  return (
    <p ref={lineRef} tabIndex={-1} className={look.line} role={isFailed ? "alert" : "status"}>
      <span className={isFailed ? look.error : undefined}>
        <Mark shape={SHAPES[outcome.kind]} /> {outcome.words}
      </span>
      <FixLines fix={outcome.fix} command={outcome.command} />
      {onRetry && !outcome.isUncertain && <Button onClick={onRetry}>Retry</Button>}
    </p>
  );
}
