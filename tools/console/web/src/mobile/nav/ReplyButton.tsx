// Reply on a task that needs the owner (Home's NEEDS YOU list and the Tasks
// tab): opens Chat with `Re "<task name>": ` already typed in.
import { Button } from "../../ui";
import { useNav } from "./NavContext";

/** The Reply button for the task named `taskName`. */
export function ReplyButton({ taskName }: { taskName: string }) {
  const { reply } = useNav();
  return <Button onClick={() => reply(taskName)}>Reply</Button>;
}
