// Above a room's thread on the phone: Back, the name, mode and who is online, where you stand,
// and what has to be done at the PC.
import type { DmRow, RoomHead, RoomRow } from "../../api/rooms";
import { liveFacts, MODE_NAMES, onlineWords, RoomName, standingWords } from "../../rooms";
import { Button, Mark } from "../../ui";
import styles from "./rooms.module.css";

export interface RoomHeadBlockProps {
  head: RoomHead;
  /** The room's row in the list; null while the list lacks it. */
  row: RoomRow | DmRow | null;
  now: number;
  onBack: () => void;
}

/** `Secure · 2 of 3 online`, or a DM's `Direct message · online`. */
function Facts({ head, row }: Pick<RoomHeadBlockProps, "head" | "row">) {
  const { presence } = liveFacts(head.standing.state);
  const isDm = head.kind === "dm";
  const dmOnline = row && "online" in row && typeof row.online === "boolean" ? row.online : null;
  const online = isDm
    ? dmOnline === null
      ? ""
      : dmOnline
        ? "online"
        : "offline"
    : onlineWords(head.online, head.memberCount);
  const words = [isDm ? "Direct message" : MODE_NAMES[head.mode], presence ? online : ""];
  return <p className={styles.quiet}>{words.filter(Boolean).join(" · ")}</p>;
}

/** Where you stand when it isn't normal; what would change it is done at the PC. */
function Standing({ head, now }: { head: RoomHead; now: number }) {
  const words = standingWords(head.standing, now);
  if (!words) return null;
  const { state } = head.standing;
  // After leaving, whether a copy was kept isn't known here.
  const then = state === "below_mode" ? "Opt in at your PC." : state === "left" ? "" : words.then;
  return (
    <p>
      {words.shape && <Mark shape={words.shape} />} <strong>{words.lead}</strong> {then}
    </p>
  );
}

/** One line: votes waiting, or where the rest of the room is. */
function PcLine({ head, row }: Pick<RoomHeadBlockProps, "head" | "row">) {
  const toVote = head.kind === "room" && row && "toVote" in row ? row.toVote : 0;
  if (toVote === null) {
    return <p className={styles.hint}>? Couldn&apos;t check for join requests. Vote at your PC.</p>;
  }
  return (
    <p className={styles.hint}>
      {toVote > 0
        ? `${toVote} to vote. Vote at your PC: votes sign the room log.`
        : "Files, members, code and settings are on your PC."}
    </p>
  );
}

/** Back, the name, the facts, your standing and the line about the PC. */
export function RoomHeadBlock({ head, row, now, onBack }: RoomHeadBlockProps) {
  return (
    <div className={styles.head}>
      <div className={styles.title}>
        <Button onClick={onBack}>‹ Rooms</Button>
        <h2>
          <RoomName name={head.name} />
        </h2>
      </div>
      <Facts head={head} row={row} />
      <Standing head={head} now={now} />
      <PcLine head={head} row={row} />
    </div>
  );
}
