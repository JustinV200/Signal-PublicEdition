// One room's row: name, unread words, then mode, who is online and the flags (spec 4).
import type { RoomRow } from "../../api/rooms";
import { FullAutoBadge } from "../../status";
import { Mark, StateTag } from "../../ui";
import { RoomName } from "../people/RoomName";
import { isUnchecked, rowLabel, rowOnline, sharesWords, unreadWords } from "../words/listWords";
import { FULL_AUTO_WORDS, MODE_NAMES, UNCHECKED_WORDS } from "../words/roomWords";
import { standingWords } from "../words/standingWords";
import styles from "./list.module.css";

interface RoomRowButtonProps {
  row: RoomRow;
  isOpen: boolean;
  now: number;
  /** One more flag, in words. */
  note: string | null;
  /** The list isn't updating: who was online is old. */
  isStale?: boolean;
  onOpen(room: string): void;
}

/** A room's row as one button, read out whole by `rowLabel`. */
export function RoomRowButton(props: RoomRowButtonProps) {
  const { row, isOpen, now, note, isStale = false, onOpen } = props;
  const unread = unreadWords(row.unread);
  const shares = sharesWords(row.sharesWaiting);
  const standing = standingWords(row.standing, now);
  const online = rowOnline(row, isStale);
  return (
    <button
      type="button"
      className={styles.row}
      aria-current={isOpen ? "true" : undefined}
      aria-label={rowLabel(row, note, isStale)}
      data-room={row.id}
      data-step
      onClick={() => onOpen(row.id)}
    >
      <span className={styles.name}>
        <RoomName name={row.name} />
      </span>
      <span className={styles.unread}>
        {unread && !row.unread?.mentions && <Mark shape="disc" />} {unread}
      </span>
      <span className={styles.sub}>
        {row.mode && <span>{MODE_NAMES[row.mode]}</span>}
        {online && <span>{online}</span>}
        <span className={styles.flags}>
          {note && <StateTag shape="diamond" word={note} isStrong />}
          {(row.toVote ?? 0) > 0 && <StateTag shape="diamond" word={`${row.toVote} to vote`} />}
          {shares && <StateTag shape="diamond" word={shares} />}
          {/* Never null: the badge would then follow this PC's own full auto. */}
          <FullAutoBadge on={row.fullAuto === true} small title={FULL_AUTO_WORDS} />
          {isUnchecked(row) && <span className={styles.unchecked}>{UNCHECKED_WORDS}</span>}
          {standing?.flag &&
            (standing.shape ? (
              <StateTag shape={standing.shape} word={standing.flag} />
            ) : (
              <span className={styles.unchecked}>{standing.flag}</span>
            ))}
        </span>
      </span>
    </button>
  );
}
