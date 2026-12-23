// The question that takes the place of a tool or setup row's buttons when Remove is pressed: what
// removing stops (the tool's or setup's own impact words), then Yes or No. Shared by both sources.
import { ConfirmInPlace } from "../../../../../ui";
import { removeQuestion } from "../../data/rowWords";
import type { ScheduleRow } from "../../data/types";
import type { RowActions } from "../hooks/useRowActions";

interface RemoveConfirmProps {
  row: ScheduleRow;
  actions: RowActions;
  /** Closes the question (after Yes has finished, or on No). */
  onDone: () => void;
}

/** `Remove "<name>"? <impact>` with Yes and No. */
export function RemoveConfirm({ row, actions, onDone }: RemoveConfirmProps) {
  return (
    <ConfirmInPlace
      question={removeQuestion(row)}
      onYes={async () => {
        await actions.act(row, "remove");
        onDone();
      }}
      onNo={onDone}
    />
  );
}
