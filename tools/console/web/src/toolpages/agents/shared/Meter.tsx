// A small meter for the agents pages (usage's windows, later the sessions' context
// use): a track and a fill to a percent. The number is always shown in text beside
// it by the caller; the meter only repeats it, so it never carries a value alone.
import styles from "./meter.module.css";

interface MeterProps {
  /** Percent 0 to 100; values outside are clamped for drawing. */
  percent: number;
  /** What it measures, for screen readers (`5-hour window used`). */
  label: string;
  /** `thick` is 8px (usage), `thin` is 2px (a row's context use). */
  size: "thick" | "thin";
}

const MAX_PERCENT = 100;

/** A track with a fill to `percent`. */
export function Meter({ percent, label, size }: MeterProps) {
  const shown = Math.min(MAX_PERCENT, Math.max(0, percent));
  return (
    <div
      className={`${styles.track} ${size === "thick" ? styles.thick : styles.thin}`}
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={MAX_PERCENT}
      aria-valuenow={Math.round(shown)}
    >
      <div className={styles.fill} style={{ width: `${shown}%` }} />
    </div>
  );
}
