// The Chat tab: the shared chat thread, and the unread words beside the tab's label.
import { ChatThread, unreadWords } from "../../../../rooms";
import type { RoomTab, RoomTabProps } from "../room/types";
import { ListReading } from "../shared/ListReading";

/** `3 new`, `@ 1 mention`, from the chat thread's count alone. */
function ChatWords({ unread }: RoomTabProps) {
  return unreadWords(unread && { ...unread, agent: 0 }) || null;
}

function ChatPanel({ room, unread, now, isListFresh }: RoomTabProps) {
  // The log looks at `unread` once, so it mounts only on a current count.
  if (isListFresh === false) return <ListReading what="chat" />;
  return <ChatThread room={room} unread={unread} now={now} />;
}

const Chat: RoomTab = { id: "chat", label: "Chat", Panel: ChatPanel, Words: ChatWords };

export default Chat;
