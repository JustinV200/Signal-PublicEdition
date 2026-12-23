// An agent wait's buttons: Edit, Cancel (asks in place), Open in Home, History. Edit is off when
// the wait has fired or ended or its schedule is gone (the row's `whyNot.edit`); an event wait's
// Edit is on (only its words change, the form locks its trigger). While writes are off Edit and
// Cancel carry the check's words.
import { useState } from "react";
import { Button, ConfirmInPlace } from "../../../../../ui";
import { EditButton } from "./EditButton";
import type { RowButtonsProps } from "./props";

const NO_WAIT_REASON = "it isn't waiting";
const NO_EDIT_REASON = "this wait can't be changed";

/** The wait's buttons. */
export function WaitButtons({
  row,
  writesOff,
  actions,
  nav,
  onEdit,
  agentName,
  isHistoryOpen,
  onToggleHistory,
}: RowButtonsProps) {
  const [isConfirming, setIsConfirming] = useState(false);
  const hasWait = row.key.startsWith("wait:");
  if (isConfirming) {
    return (
      <ConfirmInPlace
        question={`Cancel this wait? ${agentName} won't be told when it happens.`}
        onYes={async () => {
          await actions.act(row, "cancel");
          setIsConfirming(false);
        }}
        onNo={() => setIsConfirming(false)}
      />
    );
  }
  const editReason = writesOff ?? (row.canEdit ? undefined : (row.whyNot.edit ?? NO_EDIT_REASON));
  return (
    <>
      <EditButton row={row} reason={editReason} onEdit={onEdit} />
      <Button
        quietReason={writesOff ?? (hasWait ? undefined : NO_WAIT_REASON)}
        onClick={() => setIsConfirming(true)}
      >
        Cancel
      </Button>
      <Button onClick={() => nav.openAgent(row.agent)}>Open in Home</Button>
      {row.itemId && (
        <Button expanded={isHistoryOpen} onClick={onToggleHistory}>
          History
        </Button>
      )}
    </>
  );
}
