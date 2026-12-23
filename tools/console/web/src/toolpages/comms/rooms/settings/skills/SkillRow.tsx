// One skill in the room's list. Its name, description and problem are members' words: each
// follows ours, with hidden characters marked, and can't pass for the row's state.
import { useState } from "react";
import { refreshRoom } from "../../../../../rooms";
import { unapproveRoomSkill } from "../../../../../api/rooms";
import type { RoomSkill } from "../../../../../api/rooms";
import { CutName, filesWords } from "../../../../../skills";
import { Button, Mark } from "../../../../../ui";
import { TakeBack } from "../form";
import { skillState, takenBackWords } from "./skillWords";
import styles from "./skills.module.css";

/** A description this long is held to two lines until asked for. */
const LONG_CHARS = 140;

export interface SkillRowProps {
  room: string;
  row: RoomSkill;
  /** False when the list is from before a failed read: no state is claimed. */
  isFresh: boolean;
  isAutoMaybeOn: boolean;
  /** Absent where reviewing isn't offered. */
  onReview?: () => void;
}

function Description({ text }: { text: string }) {
  const [isAll, setIsAll] = useState(false);
  const isLong = text.length > LONG_CHARS || text.includes("\n");
  return (
    <div>
      <p className={isAll || !isLong ? styles.words : `${styles.words} ${styles.clamped}`}>
        Description: <CutName text={text} />
      </p>
      {isLong && !isAll && <Button onClick={() => setIsAll(true)}>Show all</Button>}
    </div>
  );
}

export function SkillRow({ room, row, isFresh, isAutoMaybeOn, onReview }: SkillRowProps) {
  const state = skillState(row);
  return (
    <li className={styles.row}>
      {isFresh ? (
        <p className={styles.words}>
          <Mark shape={state.shape} /> {state.words}
          {row.problem !== null && (
            <>
              : <CutName text={row.problem} />
            </>
          )}
        </p>
      ) : (
        <p className={styles.words}>? Couldn&apos;t check</p>
      )}
      <p className={styles.words}>
        Skill: <CutName text={row.name} />
      </p>
      {row.description && <Description text={row.description} />}
      <p className={styles.meta}>{filesWords(row)}</p>
      <div className={styles.buttons}>
        {onReview && row.problem === null && <Button onClick={onReview}>Review</Button>}
        <TakeBack
          label="Take approval back"
          done={takenBackWords(isAutoMaybeOn)}
          run={() => unapproveRoomSkill(room, row.name)}
          onSettled={() => refreshRoom(room)}
          isOffered={!isFresh || state.canTakeBack}
        />
      </div>
    </li>
  );
}
