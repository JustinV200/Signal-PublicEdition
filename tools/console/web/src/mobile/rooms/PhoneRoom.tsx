// One room on the phone: its head, then Chat with the box, or the agent thread to read. The
// threads are the desktop's own (rooms); what only the PC can do is said, never offered.
import { useState } from "react";
import type { DmRow, RoomHead, RoomRow } from "../../api/rooms";
import {
  AgentThread,
  ChatThread,
  refreshRoom,
  useRoomHead,
  useRoomWatch,
  writeBlock,
} from "../../rooms";
import type { ListingView } from "../../rooms";
import { useTicker } from "../../time";
import { Button, Mark } from "../../ui";
import { RoomBox } from "./RoomBox";
import { RoomHeadBlock } from "./RoomHeadBlock";
import { RoomNotice } from "./RoomNotice";
import styles from "./rooms.module.css";

const TICK_MS = 30_000;
const THREADS = [
  ["chat", "Chat"],
  ["agent", "Agent"],
] as const;
type Thread = (typeof THREADS)[number][0];

/** Back to the list: an open room is always the history entry after it. */
const back = () => history.back();

/** The room's row, from the rooms or the DMs. */
function rowOf({ listing }: ListingView, id: string): RoomRow | DmRow | null {
  return [...(listing?.rooms ?? []), ...(listing?.dms ?? [])].find((row) => row.id === id) ?? null;
}

/** The thread's log, mounted only on a current unread count: it looks at it once. */
function ThreadView(props: {
  head: RoomHead;
  row: RoomRow | DmRow | null;
  thread: Thread;
  now: number;
  isStale: boolean;
}) {
  const { head, row, thread, now, isStale } = props;
  const unread = row?.unread ?? null;
  if (thread === "chat") return <ChatThread room={head} unread={unread} now={now} />;
  return (
    <AgentThread
      room={head}
      unread={unread}
      now={now}
      blockedWhy={writeBlock(head.standing)}
      ownerBlockedWhy={null}
      isStale={isStale}
      buttonsElsewhere="Compact and Clear are on your PC."
    />
  );
}

/** An open room: head, threads and box; a notice while it can't be drawn. */
export function PhoneRoom({ roomId, view }: { roomId: string; view: ListingView }) {
  const head = useRoomHead(roomId);
  const now = useTicker(TICK_MS);
  useRoomWatch(roomId);
  const [asked, setThread] = useState<Thread>("chat");
  const row = rowOf(view, roomId);
  const { listing, isFresh } = view;
  // A short list says nothing about what it lacks.
  const isUnlisted =
    isFresh && !view.error && listing !== null && !row && !listing.unchecked.includes("rooms");
  const isGone = head.error?.code === "no_room" || isUnlisted;
  const { data, error } = head;
  if (isGone || !data) {
    return <RoomNotice roomId={roomId} isGone={isGone} error={error} onBack={back} />;
  }

  const hasAgent = data.kind !== "dm" && data.mode !== "chat_only";
  const thread = hasAgent ? asked : "chat";
  return (
    <section className={`frame ${styles.room}`} aria-label="Room">
      <div className={styles.middle}>
        <RoomHeadBlock head={data} row={row} now={now} onBack={back} />
        {error && (
          <p role="status">
            <Mark shape="half" /> Not updating: {error.error}
            <Button onClick={() => refreshRoom(roomId)}>Check again</Button>
          </p>
        )}
        {hasAgent && (
          <div className={styles.tabs}>
            {THREADS.map(([id, label]) => (
              <button
                key={id}
                type="button"
                className={id === thread ? `${styles.tab} ${styles.on}` : styles.tab}
                aria-pressed={id === thread}
                onClick={() => setThread(id)}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        <div>
          {isFresh ? (
            <ThreadView head={data} row={row} thread={thread} now={now} isStale={error !== null} />
          ) : (
            <p role="status">
              <Mark shape="dashedRing" /> Reading…
            </p>
          )}
        </div>
      </div>
      {thread === "chat" ? (
        <RoomBox room={data} />
      ) : (
        <p className={styles.dock}>Ask the room agent, or answer it, at your PC.</p>
      )}
    </section>
  );
}
