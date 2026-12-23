// The Updates card's button row: Update (state available), Hand to Claude
// (state needs Claude, with the server's prompt), Check now and Undo last
// update. While an update runs the buttons are off with a tooltip-only reason
// (the status already says it).
import { Button } from "../../../../ui";
import { HandToClaude } from "../../../../views/setup";
import { sectionStyles } from "../../../../settingskit";

const RUNNING_REASON = "an update is running";

interface UpdateButtonsProps {
  isAvailable: boolean;
  canUndo: boolean;
  isBusy: boolean;
  isChecking: boolean;
  /** The server's hand-off message to offer; null shows no Hand to Claude. */
  handOffPrompt: string | null;
  onUpdate: () => void;
  onCheck: () => void;
  onUndo: () => void;
}

/** The row. */
export function UpdateButtons(props: UpdateButtonsProps) {
  const { isAvailable, canUndo, isBusy, isChecking, handOffPrompt } = props;
  const quietReason = isBusy ? RUNNING_REASON : undefined;
  return (
    <div className={sectionStyles.buttons}>
      {isAvailable && (
        <Button primary onClick={props.onUpdate} quietReason={quietReason}>
          Update
        </Button>
      )}
      {handOffPrompt && (
        <HandToClaude
          what="Signal update"
          output={[]}
          prompt={handOffPrompt}
          beforeSend="sends the update to Claude"
        />
      )}
      <Button onClick={props.onCheck} pending={isChecking} quietReason={quietReason}>
        Check now
      </Button>
      {canUndo && (
        <Button onClick={props.onUndo} quietReason={quietReason}>
          Undo last update
        </Button>
      )}
    </div>
  );
}
