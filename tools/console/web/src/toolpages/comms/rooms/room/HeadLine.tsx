// The line under the room's name (spec 7): mode, your role, who is online, sync and full auto.
import type { DmRow, RoomHead } from "../../../../api/rooms";
import {
  FULL_AUTO_WORDS,
  lastSeenWords,
  liveFacts,
  MODE_NAMES,
  onlineWords,
  syncedWords,
} from "../../../../rooms";
import { FullAutoBadge } from "../../../../status";
import { Mark, StateTag } from "../../../../ui";
import styles from "./room.module.css";

interface HeadLineProps {
  head: RoomHead;
  /** A DM's row in the list; null for a room, or while the list lacks it. */
  dm: DmRow | null;
  now: number;
  /** The pane says `Not updating`: who was online, and a sync in progress, are old. */
  isStale?: boolean;
}

function DmFacts(props: { dm: DmRow | null; now: number; hasPresence: boolean }) {
  const { dm, now, hasPresence } = props;
  if (!dm) return <span>Direct message</span>;
  const seen = dm.online ? "" : lastSeenWords(dm.lastSeen, now);
  return (
    <>
      <span>Direct message · {dm.folder ? "chat + folder" : "chat only"}</span>
      {/* Only an open one says who is there; null is couldn't check, so nothing. */}
      {hasPresence && dm.state === "open" && dm.online !== null && (
        <StateTag
          shape={dm.online ? "disc" : "ring"}
          word={`${dm.online ? "online" : "offline"}${seen && ` · ${seen}`}`}
        />
      )}
    </>
  );
}

function RoomFacts({ head, isStale }: { head: RoomHead; isStale: boolean }) {
  const facts = liveFacts(head.standing.state);
  const online = facts.presence && !isStale ? onlineWords(head.online, head.memberCount) : "";
  return (
    <>
      <span>{MODE_NAMES[head.mode]}</span>
      {facts.role &&
        (head.you.role ? (
          <span>you: {head.you.role}</span>
        ) : (
          <span className={styles.unsure}>? your role: couldn&apos;t check</span>
        ))}
      {online && <StateTag shape="disc" word={online} />}
    </>
  );
}

export function HeadLine({ head, dm, now, isStale = false }: HeadLineProps) {
  const { presence } = liveFacts(head.standing.state);
  const synced = presence ? syncedWords(head.lastSynced, now) : "";
  // Null (couldn't check) is said under the head, by the needs-you stack.
  const shares = head.sharesWaiting ?? 0;
  return (
    <div className={styles.head} data-place-heading tabIndex={-1}>
      {head.kind === "dm" ? (
        <DmFacts dm={head.dm ?? dm} now={now} hasPresence={presence && !isStale} />
      ) : (
        <RoomFacts head={head} isStale={isStale} />
      )}
      {presence && !isStale && head.syncing ? (
        <span>
          <Mark shape="half" /> syncing
        </span>
      ) : (
        synced && <span>{synced}</span>
      )}
      {shares > 0 && (
        <StateTag shape="diamond" word={`${shares} ${shares === 1 ? "file" : "files"} to check`} />
      )}
      {/* Unknown is said, and never handed to the badge: it would show this PC's own setting. */}
      {head.fullAuto === null && (
        <span className={styles.unsure}>? full auto: couldn&apos;t check</span>
      )}
      {head.fullAuto && (
        <>
          <FullAutoBadge on title={FULL_AUTO_WORDS} />
          <span className={styles.quiet}>{FULL_AUTO_WORDS}</span>
        </>
      )}
    </div>
  );
}
