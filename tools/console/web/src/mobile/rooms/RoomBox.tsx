// The box under a room's chat: who reads it, the message box and why the text is still there.
// Its draft and sending live in sendRoom.ts.
import type { RoomHead } from "../../api/rooms";
import { RoomName, writeBlock } from "../../rooms";
import { useStore } from "../../state";
import { Mark } from "../../ui";
import { MessageBox } from "../chat";
import styles from "./rooms.module.css";
import { editDraft, sendRoom, useRoomDraft } from "./sendRoom";

const BOX_ID = "mobile-room-message";

/** `room`'s message box, off with the reason where nothing can be written. */
export function RoomBox({ room }: { room: RoomHead }) {
  const { dispatch } = useStore();
  const draft = useRoomDraft(room.id);
  const blocked = writeBlock(room.standing);
  const send = async () => {
    if ((await sendRoom(room.id)) === "signedOut") dispatch({ type: "auth", auth: "out" });
  };
  return (
    <div className={styles.dock}>
      <p className={styles.quiet}>
        {room.kind === "dm" ? "To " : "To everyone in "}
        <RoomName name={room.name} />
      </p>
      <MessageBox
        id={BOX_ID}
        label="Message"
        placeholder="Message…"
        value={draft.text}
        onChange={(text) => editDraft(room.id, text)}
        isReadOnly={draft.isSending}
        send={{
          onClick: () => void send(),
          disabledReason: blocked ?? undefined,
          quietReason: draft.text.trim() ? undefined : "type a message first",
          isPending: draft.isSending,
        }}
      />
      {draft.words && (
        <p className={styles.problem} role="alert">
          <Mark shape="half" /> {draft.words}
        </p>
      )}
    </div>
  );
}
