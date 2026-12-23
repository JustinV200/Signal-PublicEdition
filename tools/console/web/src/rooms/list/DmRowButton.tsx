// One direct message's row: the person, where it stands, and whether they're online (spec 4).
import type { DmRow } from "../../api/rooms";
import { Mark, StateTag } from "../../ui";
import { KeyedName } from "../people/KeyedName";
import { unreadWords } from "../words/listWords";
import { lastSeenWords } from "../words/timeWords";
import styles from "./list.module.css";

interface DmRowButtonProps {
  dm: DmRow;
  isOpen: boolean;
  now: number;
  /** The list isn't updating: who was online is old. */
  isStale?: boolean;
  onOpen(room: string): void;
}

/** Only an open message has someone to be online; the others say where they stand. */
function Standing({ dm, now, isStale }: { dm: DmRow; now: number; isStale: boolean }) {
  if (dm.state === "waiting") return <StateTag shape="half" word="waiting for them to accept" />;
  if (dm.state === "ended") return <StateTag shape="square" word="ended" />;
  if (dm.state === "unknown" || (!isStale && dm.online === null))
    return <span>? couldn&apos;t check</span>;
  if (isStale) return null;
  const seen = dm.online ? "" : lastSeenWords(dm.lastSeen, now);
  return (
    <>
      <StateTag shape={dm.online ? "disc" : "ring"} word={dm.online ? "online" : "offline"} />
      {seen && <span>{seen}</span>}
    </>
  );
}

/** A direct message's row as one button. */
export function DmRowButton({ dm, isOpen, now, isStale = false, onOpen }: DmRowButtonProps) {
  const unread = unreadWords(dm.unread);
  return (
    <button
      type="button"
      className={styles.row}
      aria-current={isOpen ? "true" : undefined}
      data-room={dm.id}
      data-step
      onClick={() => onOpen(dm.id)}
    >
      <span className={`${styles.name} ${styles.person}`}>
        <KeyedName person={dm.person} />
      </span>
      <span className={styles.unread}>
        {unread && !dm.unread?.mentions && <Mark shape="disc" />} {unread}
      </span>
      <span className={styles.sub}>
        <Standing dm={dm} now={now} isStale={isStale} />
        {dm.folder && <span>chat + folder</span>}
        {dm.blocked && <span>blocked</span>}
      </span>
    </button>
  );
}
