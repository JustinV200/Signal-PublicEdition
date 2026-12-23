// One allowed command (ds7 6): its name in 600, its argv in inline code, how many schedules
// use it, then Edit and Remove (both change only the draft; Save list is the write). A refusal
// of the entry reads under it with the cross mark. Names and argv are text nodes.
import { Button, Mark } from "../../../../ui";
import type { CommandEntry } from "./commandsModel";
import { usedByWords } from "./commandsModel";
import styles from "./advanced.module.css";

/** Why Edit and Remove are off while the list is reading or the dialog is up. */
export const LOCKED_WORDS = "wait for the desktop dialog or the list read";

interface CommandRowProps {
  entry: CommandEntry;
  usedBy: number;
  error: string | undefined;
  isLocked: boolean;
  onEdit: () => void;
  onRemove: () => void;
}

/** A list row. */
export function CommandRow({ entry, usedBy, error, isLocked, onEdit, onRemove }: CommandRowProps) {
  return (
    <li className={styles.row}>
      <span className={styles.text}>
        <span className={styles.name}>{entry.name}</span>
        <code>{entry.argv.join(" ")}</code>
        <span className={styles.quiet}>{usedByWords(usedBy)}</span>
      </span>
      <span className={styles.acts}>
        <Button quietReason={isLocked ? LOCKED_WORDS : undefined} onClick={onEdit}>
          Edit
        </Button>
        <Button quietReason={isLocked ? LOCKED_WORDS : undefined} onClick={onRemove}>
          Remove
        </Button>
      </span>
      {error && (
        <span className={styles.rowError}>
          <Mark shape="cross" />
          {error}
        </span>
      )}
    </li>
  );
}
