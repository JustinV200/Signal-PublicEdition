// The Tasks page: the managers' tasks, mirrored from the sessions daemon.
// The header gives the counts and the usage line; active tasks are listed
// with the ones that need the owner first, then the server's order (most
// finished first), then the queued and done groups. A read only: nothing here
// sends a request.
import type { ReactNode } from "react";
import type { TaskInfo } from "../../api";
import { EmptyState } from "../../empty";
import { useStore } from "../../state";
import { useTicker } from "../../time";
import { DoneGroup } from "./DoneGroup";
import styles from "./tasks.module.css";
import { needsYouFirst } from "./taskOrder";
import { TaskRow } from "./TaskRow";
import { NAMES_SHOWN, headerCounts, queuedHeading, taskNames, usageWords } from "./taskWords";

const TICK_MS = 30_000;
const EMPTY = "No tasks right now. Claude lists its work here when it starts some.";

function names(tasks: TaskInfo[]): string {
  const more = tasks.length > NAMES_SHOWN ? ` · + ${tasks.length - NAMES_SHOWN} more` : "";
  return taskNames(tasks.slice(0, NAMES_SHOWN)) + more;
}

/** A grouped line: its heading, then the names it holds. */
function Group({ heading, tasks }: { heading: string; tasks: TaskInfo[] }) {
  if (tasks.length === 0) return null;
  return (
    <div className={styles.group}>
      <div className={styles.groupHead}>{heading}</div>
      <div className={styles.groupNames}>{names(tasks)}</div>
    </div>
  );
}

/**
 * The tasks view.
 *
 * @param taskAction A control for an active task's row, or nothing (the phone
 *   page's Reply on the rows that need the owner); the desktop passes none.
 */
export function TasksView({ taskAction }: { taskAction?: (task: TaskInfo) => ReactNode } = {}) {
  const { tasks } = useStore().state;
  const now = useTicker(TICK_MS);
  const total = tasks ? tasks.active.length + tasks.queued.length + tasks.done.length : 0;

  return (
    <div className="frame view">
      <div className="view-header">
        <span className="hud-label">Tasks</span>
        {tasks && <span className={styles.counts}>{headerCounts(tasks)}</span>}
        <span className={styles.usage}>{usageWords(tasks?.usage ?? null, now)}</span>
      </div>
      {!tasks || total === 0 ? (
        <EmptyState label="Nothing in progress">{EMPTY}</EmptyState>
      ) : (
        <>
          <ul className={styles.list}>
            {needsYouFirst(tasks.active).map((task) => (
              <TaskRow key={task.id} task={task} action={taskAction?.(task)} />
            ))}
          </ul>
          <Group heading={queuedHeading(tasks.queued)} tasks={tasks.queued} />
          <DoneGroup tasks={tasks.done} />
        </>
      )}
    </div>
  );
}
