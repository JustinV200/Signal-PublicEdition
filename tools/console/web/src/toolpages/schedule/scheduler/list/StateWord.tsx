// A row's state: its mark and its word, tinted by the state's tone (the tint only repeats them).
import { Mark } from "../../../../ui";
import { STATE_LOOK } from "../data/rowWords";
import type { Tone } from "../data/rowWords";
import type { RowState } from "../data/types";
import styles from "./list.module.css";

const TONE_CLASS: Record<Tone, string> = {
  ok: styles.toneOk,
  warn: styles.toneWarn,
  error: styles.toneError,
  off: styles.toneOff,
};

/** `● Scheduled`, `◆ Blocked`... */
export function StateWord({ state }: { state: RowState }) {
  const look = STATE_LOOK[state];
  return (
    <span className={`${styles.state} ${TONE_CLASS[look.tone]}`}>
      <Mark shape={look.shape} />
      {look.word}
    </span>
  );
}
