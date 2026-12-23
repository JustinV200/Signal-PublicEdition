// The Sleep mode's big state (ds6 spec 3): `● Sleep mode is on` / `○ Sleep mode is off` in the
// display face, the until / since line under it, and, while on with the keeper gone, the
// `✗ Keeper not running` warning with its sentence.
import { Mark } from "../../../ui";
import type { SleepData } from "./parse";
import { stateWords } from "./sleepWords";
import styles from "./sleepmode.module.css";

const KEEPER_SENTENCE =
  "The PC isn't held awake and input won't wake the screens. Press Wake, then sleep again if you like.";

/** The state, its line and the keeper warning. */
export function SleepStateBlock({ view, now }: { view: SleepData; now: number }) {
  const words = stateWords(view, now);
  return (
    <div className={styles.stateBlock}>
      <p className={styles.state}>
        <Mark shape={words.isOn ? "disc" : "ring"} /> {words.title}
      </p>
      <p className={styles.line}>{words.line}</p>
      {words.isOn && !view.isKeeperRunning && (
        <p className={styles.keeper}>
          <span className={styles.keeperHead}>
            <Mark shape="cross" /> Keeper not running
          </span>{" "}
          {KEEPER_SENTENCE}
        </p>
      )}
    </div>
  );
}
