// A scheduler item's buttons: Run now, Pause or Resume, Edit, Delete (asks in place), History.
// While writes are off the four write buttons are disabled with the check's words.
import { useState } from "react";
import { Button, ConfirmInPlace } from "../../../../../ui";
import { displayName } from "../../data/rowWords";
import { canEditItem } from "../../form";
import { EditButton } from "./EditButton";
import { isPending } from "./props";
import type { RowButtonsProps } from "./props";

/** Why Edit is off for an item the form can't read (an unknown trigger or action, `message_agent`). */
const NOT_EDITABLE_REASON =
  "this schedule's trigger or action can't be changed here; ask Main to change it";
const ENDED_RUN_REASON = "it has ended: edit its limits to run it again";

/** The scheduler item's buttons. */
export function SchedulerButtons({
  row,
  writesOff,
  actions,
  onEdit,
  isHistoryOpen,
  onToggleHistory,
}: RowButtonsProps) {
  const [isConfirming, setIsConfirming] = useState(false);
  const editReason =
    writesOff ?? (row.item && canEditItem(row.item) ? undefined : NOT_EDITABLE_REASON);
  const isPaused = row.state === "paused";
  if (isConfirming) {
    return (
      <ConfirmInPlace
        question={`Delete "${displayName(row)}"? Its run history stays until the log trims it.`}
        onYes={async () => {
          await actions.act(row, "delete");
          setIsConfirming(false);
        }}
        onNo={() => setIsConfirming(false)}
      />
    );
  }
  const runReason = writesOff ?? (row.state === "ended" ? ENDED_RUN_REASON : undefined);
  return (
    <>
      <Button
        quietReason={runReason}
        pending={isPending(actions, row, "run")}
        onClick={() => void actions.act(row, "run")}
      >
        Run now
      </Button>
      <Button
        quietReason={writesOff}
        pending={isPending(actions, row, "pause", "resume")}
        onClick={() => void actions.act(row, isPaused ? "resume" : "pause")}
      >
        {isPaused ? "Resume" : "Pause"}
      </Button>
      <EditButton row={row} reason={editReason} onEdit={onEdit} />
      <Button quietReason={writesOff} onClick={() => setIsConfirming(true)}>
        Delete
      </Button>
      <Button expanded={isHistoryOpen} onClick={onToggleHistory}>
        History
      </Button>
    </>
  );
}
