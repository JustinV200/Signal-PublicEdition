// Where you stand in the room when it isn't normal (spec 4.1), with the way out.
import type { RoomHead } from "../../../../api/rooms";
import { look, refreshRoom, standingWords } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { openPlace, openTab, useNav } from "../nav";
import styles from "./room.module.css";

export function StandingBlock({ head, now }: { head: RoomHead; now: number }) {
  const { hiddenCards } = useNav();
  const words = standingWords(head.standing, now);
  if (!words) return null;
  const { state } = head.standing;
  // Leaving can delete the copy and the folder's path stays, so promise none; with no folder,
  // say nothing of it.
  const left =
    head.folder === null
      ? ""
      : "If you kept your copy, it's still on this PC. Nothing new arrives.";
  const then = state === "left" ? left : words.then;
  const canLeave = state === "removed" || state === "ended";
  // The opt-in card asks by itself until it is put away.
  const canOptIn = state === "below_mode" && hiddenCards.has(`optIn:${head.id}`);
  const isUnknown = state === "unknown";
  return (
    <div className={styles.standing}>
      <p className={styles.lead}>
        {words.shape && <Mark shape={words.shape} />} {words.lead}
      </p>
      {then && <p className={styles.quiet}>{then}</p>}
      {(canLeave || canOptIn || isUnknown) && (
        <div className={`${look.buttons} ${styles.after}`}>
          {isUnknown && <Button onClick={() => refreshRoom(head.id)}>Check again</Button>}
          {canLeave && (
            <Button onClick={() => openTab(head.id, "settings", "leave")}>Leave room</Button>
          )}
          {canOptIn && (
            <Button onClick={() => openPlace({ kind: "optIn", room: head.id, name: head.name })}>
              Review and opt in
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
