// Your own pending join: where it stands, and a click to its screen (spec 4 item 3).
import type { JoiningRow, JoinStage } from "../../api/rooms";
import { StateTag } from "../../ui";
import type { MarkShape } from "../../ui";
import { RoomName } from "../people/RoomName";
import { joiningWords } from "../words/listWords";
import styles from "./list.module.css";

const ENDED_SHAPES: Partial<Record<JoinStage, MarkShape>> = {
  denied: "cross",
  refused: "cross",
  left: "square",
  removed: "square",
  ended: "square",
};

interface JoiningRowButtonProps {
  row: JoiningRow;
  isOpen: boolean;
  onOpen(row: JoiningRow): void;
}

/** A pending join's row as one button. */
export function JoiningRowButton({ row, isOpen, onOpen }: JoiningRowButtonProps) {
  return (
    <button
      type="button"
      className={styles.row}
      aria-current={isOpen ? "true" : undefined}
      data-room={row.room}
      onClick={() => onOpen(row)}
    >
      <span className={styles.name}>
        <RoomName name={row.name} />
      </span>
      <span className={styles.sub}>
        <StateTag
          shape={(row.stage && ENDED_SHAPES[row.stage]) ?? "half"}
          word={joiningWords(row)}
          wraps
        />
      </span>
    </button>
  );
}
