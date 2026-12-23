// The phone page's top: status only. The first line is the brand (the radar
// mark and "Signal"), the FULL AUTO badge while full auto is on, the
// owner's away state while not Here (`Away until Sun 21:00`, `Asleep`) and the
// link to the PC in words with a shape (a Refresh button joins it only while
// the data may be old); the second is Claude's state. Each state is worded,
// so a greyscale screen loses nothing.
import { useStore } from "../../state";
import { FullAutoBadge, HeaderBrand, titleAwayWords } from "../../status";
import { useTicker } from "../../time";
import { Button, Mark } from "../../ui";
import { claudeWords, pcWords } from "../words";
import type { LiveWords } from "../words";
import styles from "./shell.module.css";

// The offline countdown and the working clock count in seconds.
const TICK_MS = 1000;

/** A status line's shape (if any), then its words. */
function Line({ words }: { words: LiveWords }) {
  return (
    <span className={styles.words}>
      {words.shape && <Mark shape={words.shape} />}
      {words.text}
    </span>
  );
}

/** The two status lines. */
export function TopLine() {
  const { state, dispatch } = useStore();
  const now = useTicker(TICK_MS);
  const pc = pcWords(state, now);
  const away = titleAwayWords(state.server?.away);
  return (
    <header className={`frame ${styles.top}`}>
      <div className={styles.line}>
        <HeaderBrand />
        <FullAutoBadge />
        {away && (
          <span className={styles.away} title={away.tooltip}>
            {away.word}
            {away.until}
          </span>
        )}
        <span className={styles.pc}>
          <Line words={pc} />
          {pc.isStale && <Button onClick={() => dispatch({ type: "refresh" })}>Refresh</Button>}
        </span>
      </div>
      <div className={styles.line}>
        <Line words={claudeWords(state, now)} />
      </div>
    </header>
  );
}
