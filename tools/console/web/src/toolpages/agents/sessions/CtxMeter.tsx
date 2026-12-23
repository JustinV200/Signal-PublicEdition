// `ctx 41%` and a 2px meter: how full an agent's context is. The number is the words;
// the meter only repeats it. Nothing when the daemon has no figure.
import { Meter } from "../shared/Meter";
import styles from "./sessions.module.css";

/** The context figure of one agent. */
export function CtxMeter({ pct }: { pct: number | null }) {
  if (pct === null) return null;
  return (
    <span className={styles.ctx}>
      ctx {Math.round(pct)}%
      <span className={styles.ctxBar}>
        <Meter percent={pct} label="Context used" size="thin" />
      </span>
    </span>
  );
}
