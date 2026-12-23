// `Mark all read` beside Home's `Agents` title while any agent has new messages: clears every
// row's `N new` at once (the tab's count follows). The line after says how many it cleared.
import { useState } from "react";
import { markRead } from "../../../api";
import { Button } from "../../../ui";
import styles from "./tree.module.css";
import { useFailureWords } from "./useFailureWords";

/** @param total How many unread messages the tree shows now (0 hides the button). */
export function MarkAllRead({ total }: { total: number }) {
  const wordsOf = useFailureWords();
  const [line, setLine] = useState("");
  const [isPending, setIsPending] = useState(false);

  const markAll = async () => {
    setLine("");
    setIsPending(true);
    try {
      await markRead(null);
      setLine(`Marked ${total} ${total === 1 ? "message" : "messages"} read.`);
    } catch (error) {
      setLine(`Couldn't mark them read: ${wordsOf(error)}`);
    }
    setIsPending(false);
  };

  return (
    <>
      {total > 0 && (
        <Button
          title="Mark every agent's new messages as read"
          pending={isPending}
          onClick={() => void markAll()}
        >
          Mark all read
        </Button>
      )}
      {line && (
        <p className={styles.line} role="status">
          {line}
        </p>
      )}
    </>
  );
}
