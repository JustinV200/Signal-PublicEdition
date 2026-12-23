// Where a direct message stands when nobody can write in it, with the way on.
import type { DmRow } from "../../../../api/rooms";
import { keyedName, look, refreshRoom } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { openPlace } from "../nav";
import styles from "../room/room.module.css";
import { ENDED_WORDS, UNKNOWN_WORDS, WAITING_WORDS } from "./dmWords";

/** Nothing while it's open. */
export function DmStanding({ dm }: { dm: DmRow }) {
  if (dm.state === "open") return null;
  const isWaiting = dm.state === "waiting";
  const isEnded = dm.state === "ended";
  const words = isWaiting
    ? WAITING_WORDS(keyedName(dm.person))
    : isEnded
      ? ENDED_WORDS
      : UNKNOWN_WORDS;
  return (
    <div className={styles.standing}>
      <p className={styles.lead}>
        <Mark shape={isWaiting ? "half" : isEnded ? "square" : "cross"} /> {words}
      </p>
      {!isWaiting && (
        <div className={`${look.buttons} ${styles.after}`}>
          {isEnded ? (
            <Button onClick={() => openPlace({ kind: "newDm" })}>Start a new one</Button>
          ) : (
            <Button onClick={() => refreshRoom(dm.id)}>Check again</Button>
          )}
        </div>
      )}
    </div>
  );
}
