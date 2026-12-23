// The unread count on a tree row: a disc and `2 new`. The number and the word say it; the disc
// and its colour only repeat them. Nothing at 0.
import { Mark } from "../../ui";
import styles from "./tree.module.css";

/** `● 2 new`, or nothing when there is nothing new. */
export function UnreadBadge({ count }: { count: number }) {
  if (count <= 0) return null;
  return (
    <span
      className={styles.unread}
      role="note"
      aria-label={`${count} new ${count === 1 ? "message" : "messages"}`}
    >
      <Mark shape="disc" />
      {count} new
    </span>
  );
}
