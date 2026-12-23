// A room's or a DM's chat: the thread's log and the typing line under it. The desktop Chat tab
// and the phone both use it. Part of rooms/chat.
import { useMemo } from "react";
import type { RoomHead, Unread } from "../../api/rooms";
import { useRoomHead, useRoomPart } from "../live/useRoomReads";
import { useThread } from "../thread/data/useThread";
import { ThreadLog } from "../thread/ThreadLog";
import { liveFacts } from "../words/standingWords";
import { ChatEmpty } from "./ChatEmpty";
import { TypingLine } from "./TypingLine";
import { useTyping } from "./useTyping";
import { yourLabels } from "./yourLabels";

export interface ThreadProps {
  room: RoomHead;
  unread: Unread | null;
  now: number;
}

/** The chat thread of `room`. `unread` marks where it opens; a DM has no member list to read. */
export function ChatThread({ room, unread, now }: ThreadProps) {
  const handle = useThread(room.id, "chat", unread?.chat ?? null);
  const members = useRoomPart(room.id, room.kind === "dm" ? null : "members").data?.members;
  // Held while the part is: the log works its rows out again when these change.
  const memberKeys = useMemo(() => members?.map((member) => member.key) ?? null, [members]);
  const labels = useMemo(() => yourLabels(members?.find((member) => member.you)), [members]);
  // A failed read of the thread or the room means the daemon may be gone, and with it the word
  // that they stopped. The pane says `Not updating` for the second.
  const head = useRoomHead(room.id);
  const canShowTyping =
    liveFacts(room.standing.state).presence && !handle.view.error && !head.error;
  const typing = useTyping(room.id, room.you.key, canShowTyping);

  return (
    <>
      <ThreadLog
        handle={handle}
        room={room.id}
        thread="chat"
        you={room.you.key}
        memberKeys={memberKeys}
        yourLabels={labels}
        unread={unread?.chat ?? null}
        now={now}
        empty={<ChatEmpty room={room} />}
      />
      <TypingLine typing={typing} />
    </>
  );
}
