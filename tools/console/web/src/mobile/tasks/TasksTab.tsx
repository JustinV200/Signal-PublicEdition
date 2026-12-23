// The phone page's Tasks tab: the desktop's Tasks view as it is (counts,
// usage line, rows with the ones that need the owner first, queued and done
// groups; it already stacks below 720px), with Reply under each row that
// waits on the owner. A read only, apart from Reply opening Chat.
import type { TaskInfo } from "../../api";
import { TasksView } from "./TasksView";
import { ReplyButton } from "../nav";

/** Reply for a task that needs the owner; nothing for the rest. */
function replyFor(task: TaskInfo) {
  return task.status === "needs_you" ? <ReplyButton taskName={task.name} /> : null;
}

/** The Tasks tab. */
export function TasksTab() {
  return <TasksView taskAction={replyFor} />;
}
