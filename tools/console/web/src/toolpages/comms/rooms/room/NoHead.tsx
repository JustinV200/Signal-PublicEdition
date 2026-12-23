// A room's pane with no room to show: gone, unreadable, or still being read.
import { look, PartGate } from "../../../../rooms";
import type { PartView } from "../../../../rooms";
import type { RoomHead } from "../../../../api/rooms";
import { Button, Mark } from "../../../../ui";
import styles from "./room.module.css";

interface NoHeadProps {
  head: PartView<RoomHead>;
  /** The pane's name. */
  title: string;
  /** The sheet already says Rooms can't be read, with the fix. */
  isListDown: boolean;
  onClose(): void;
  onRetry(): void;
}

export function NoHead({ head, title, isListDown, onClose, onRetry }: NoHeadProps) {
  if (head.error?.code === "no_room") {
    return (
      <section className={styles.pane} aria-label={title}>
        <p className={look.line} role="status">
          <Mark shape="square" /> That room isn&apos;t on this PC any more.
        </p>
        <div>
          <Button onClick={onClose}>Close</Button>
        </div>
      </section>
    );
  }
  // With the list down, the fix and command are already above: only say what this pane lacks.
  return (
    <section className={styles.pane} aria-label={title}>
      {head.error && isListDown ? (
        <p className={`${look.line} ${look.error}`} role="alert">
          <Mark shape="cross" /> Couldn&apos;t read {title}: {head.error.error}
        </p>
      ) : (
        <PartGate part={head} what={title} onRetry={onRetry}>
          {() => null}
        </PartGate>
      )}
    </section>
  );
}
