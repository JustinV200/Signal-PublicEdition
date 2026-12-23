// A setup task's buttons: Pause or Resume, Edit, Remove (asks in place, with the impact), or, for
// a task that's gone, Set up again (runs at once) beside a disabled Edit and Remove. A protected
// task's Pause and Remove carry its protected words. After them, one quiet line: `Managed by
// setup` and the link to Settings > Tools.
import { useState } from "react";
import { Button } from "../../../../../ui";
import styles from "../list.module.css";
import { EditButton } from "./EditButton";
import { isPending } from "./props";
import type { RowButtonsProps } from "./props";
import { RemoveConfirm } from "./RemoveConfirm";

const NO_REASON = "setup can't do this to this task";
const RESTORE_TITLE = "Register this task again with setup's default time";

/** The words a setup button is off with, else undefined. */
const reasonFor = (isOn: boolean, why: string | null): string | undefined =>
  isOn ? undefined : (why ?? NO_REASON);

/** The setup task's buttons. */
export function SetupButtons({ row, actions, nav, onEdit, platform }: RowButtonsProps) {
  const [isConfirming, setIsConfirming] = useState(false);
  if (isConfirming) {
    return <RemoveConfirm row={row} actions={actions} onDone={() => setIsConfirming(false)} />;
  }
  const isPaused = row.state === "paused";
  const { whyNot } = row;
  const taskPlace = platform === "linux" ? "systemd" : "Task Scheduler";
  return (
    <>
      {row.canRestore ? (
        <Button
          title={RESTORE_TITLE}
          pending={isPending(actions, row, "restore")}
          onClick={() => void actions.act(row, "restore")}
        >
          Set up again
        </Button>
      ) : (
        <Button
          quietReason={reasonFor(row.canPause, whyNot.pause)}
          pending={isPending(actions, row, "pause", "resume")}
          onClick={() => void actions.act(row, isPaused ? "resume" : "pause")}
        >
          {isPaused ? "Resume" : "Pause"}
        </Button>
      )}
      <EditButton row={row} reason={reasonFor(row.canEdit, whyNot.edit)} onEdit={onEdit} />
      <Button
        title={`Remove this task from ${taskPlace}`}
        quietReason={reasonFor(row.canRemove, whyNot.remove)}
        pending={isPending(actions, row, "remove")}
        onClick={() => setIsConfirming(true)}
      >
        Remove
      </Button>
      <span className={styles.readOnly}>
        Managed by setup
        <Button onClick={nav.openSettings}>Settings &gt; Tools</Button>
      </span>
    </>
  );
}
