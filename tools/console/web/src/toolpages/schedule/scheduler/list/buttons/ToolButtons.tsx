// A tool's own schedule's buttons: Run now, Pause or Resume, Edit, Remove (asks in place). All
// four are always drawn; each that the tool can't do is disabled with the tool's words (`whyNot`),
// so no row says `offers no actions`. These don't depend on the scheduler's writes being on.
import { useState } from "react";
import { Button } from "../../../../../ui";
import { EditButton } from "./EditButton";
import { isPending } from "./props";
import type { RowButtonsProps } from "./props";
import { RemoveConfirm } from "./RemoveConfirm";

/** The reason for a verb that's off: the tool's words, else a plain fallback. */
const reasonFor = (isOn: boolean, why: string | null, tool: string): string | undefined =>
  isOn ? undefined : (why ?? `${tool} doesn't offer this`);

/** The tool schedule's buttons. */
export function ToolButtons({ row, actions, onEdit }: RowButtonsProps) {
  const [isConfirming, setIsConfirming] = useState(false);
  if (isConfirming) {
    return <RemoveConfirm row={row} actions={actions} onDone={() => setIsConfirming(false)} />;
  }
  const isPaused = row.state === "paused";
  const { whyNot, sourceLabel } = row;
  return (
    <>
      <Button
        quietReason={reasonFor(row.canRunNow, whyNot.run, sourceLabel)}
        pending={isPending(actions, row, "run")}
        onClick={() => void actions.act(row, "run")}
      >
        Run now
      </Button>
      <Button
        quietReason={reasonFor(row.canPause, whyNot.pause, sourceLabel)}
        pending={isPending(actions, row, "pause", "resume")}
        onClick={() => void actions.act(row, isPaused ? "resume" : "pause")}
      >
        {isPaused ? "Resume" : "Pause"}
      </Button>
      <EditButton
        row={row}
        reason={reasonFor(row.canEdit, whyNot.edit, sourceLabel)}
        onEdit={onEdit}
      />
      <Button
        quietReason={reasonFor(row.canRemove, whyNot.remove, sourceLabel)}
        pending={isPending(actions, row, "remove")}
        onClick={() => setIsConfirming(true)}
      >
        Remove
      </Button>
    </>
  );
}
