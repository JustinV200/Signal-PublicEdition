// The Done group's rows: six by default, then `Show all N done` / `Show fewer`. The
// choice is kept in sessionStorage (guarded: storage can be blocked), written the way
// the old Tasks view did (copied, not imported: that view goes in a later task).
import { useState } from "react";
import { Button } from "../../../ui";
import type { DerivedTask } from "./deriveTask";
import { ManagerRow } from "./ManagerRow";
import styles from "./sessions.module.css";

const STORAGE_KEY = "signal.sessions.showAllDone";
/** How many done rows show before the toggle. */
const DONE_SHOWN = 6;

function readShowAll(): boolean {
  try {
    return sessionStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function writeShowAll(isAll: boolean): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, isAll ? "1" : "0");
  } catch {
    // Storage blocked: the choice holds for this page load only.
  }
}

/** The done rows and their toggle. */
export function DoneGroup({ tasks }: { tasks: readonly DerivedTask[] }) {
  const [isAll, setIsAll] = useState(readShowAll);
  const canToggle = tasks.length > DONE_SHOWN;
  const shown = canToggle && !isAll ? tasks.slice(0, DONE_SHOWN) : tasks;
  const toggle = () => {
    writeShowAll(!isAll);
    setIsAll(!isAll);
  };
  return (
    <>
      <ul className={styles.rows}>
        {shown.map((task) => (
          <ManagerRow key={task.node.id} task={task} />
        ))}
      </ul>
      {canToggle && (
        <p className={styles.more}>
          <Button expanded={isAll} onClick={toggle}>
            {isAll ? "Show fewer" : `Show all ${tasks.length} done`}
          </Button>
        </p>
      )}
    </>
  );
}
