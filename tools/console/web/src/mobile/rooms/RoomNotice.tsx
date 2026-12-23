// A room that can't be drawn: still being read, unreadable, or one you're no longer in. What
// you had typed there is shown, so it can still be copied.
import { refreshRoom } from "../../rooms";
import { Button, Mark } from "../../ui";
import styles from "./rooms.module.css";
import { useRoomDraft } from "./sendRoom";

export interface RoomNoticeProps {
  roomId: string;
  isGone: boolean;
  /** Why the room couldn't be read; null while the first read is out. */
  error: { error: string } | null;
  onBack: () => void;
}

/** `‹ Rooms`, why there is no room here, and the draft. */
export function RoomNotice({ roomId, isGone, error, onBack }: RoomNoticeProps) {
  const { text } = useRoomDraft(roomId);
  return (
    <div className={`frame ${styles.list}`}>
      <Button onClick={onBack}>‹ Rooms</Button>
      {isGone ? (
        <p role="status">
          <Mark shape="cross" /> You&apos;re not in this room any more.
        </p>
      ) : error ? (
        <p role="alert">
          <Mark shape="cross" /> Couldn&apos;t read this room: {error.error}
          <Button onClick={() => refreshRoom(roomId)}>Check again</Button>
        </p>
      ) : (
        <p role="status">
          <Mark shape="dashedRing" /> Reading the room…
        </p>
      )}
      {text && (
        <label className={styles.typed}>
          {/* Not "not sent": it may have gone out. */}
          Still in your box:
          <textarea readOnly value={text} rows={4} />
        </label>
      )}
    </div>
  );
}
