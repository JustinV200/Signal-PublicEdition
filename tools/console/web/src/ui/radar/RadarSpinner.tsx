// The console's one "waiting on an answer" indicator: a small radar (faint range
// rings, an `--accent` rim and a sweep turning every 1.4 s) beside its words. The
// words carry the meaning (`role="status"`); the radar is decoration, hidden from
// screen readers, and stands still under reduced motion. Used by `agents`'
// `ThinkingLine`.
import styles from "./radar.module.css";

// Drawn on a 20-unit box centred on (10, 10).
const VIEW_BOX = "0 0 20 20";
const CENTER = 10;
const RIM_R = 9;
const RING_RADII = [3, 6];
// The trail: a 40° wedge behind the beam (the beam points up; the sweep turns
// clockwise), from the rim's top to (CENTER - RIM_R·sin 40°, CENTER - RIM_R·cos 40°).
const TRAIL_PATH = "M10 10 L10 1 A9 9 0 0 0 4.21 3.11 Z";

export interface RadarSpinnerProps {
  /** What it waits on, in words (`Thinking…`). Never empty: the radar never says it alone. */
  label: string;
  /** The caller's layout class (its margins); the look is the spinner's own. */
  className?: string;
}

/** A radar sweeping beside `label`, announced politely as a status. */
export function RadarSpinner({ label, className }: RadarSpinnerProps) {
  const classes = className ? `${styles.spinner} ${className}` : styles.spinner;
  return (
    <span role="status" className={classes}>
      <svg className={styles.radar} viewBox={VIEW_BOX} aria-hidden="true" focusable="false">
        {RING_RADII.map((radius) => (
          <circle key={radius} className={styles.ring} cx={CENTER} cy={CENTER} r={radius} />
        ))}
        <circle className={styles.rim} cx={CENTER} cy={CENTER} r={RIM_R} />
        <g className={styles.sweep}>
          <path className={styles.trail} d={TRAIL_PATH} />
          <line className={styles.beam} x1={CENTER} y1={CENTER} x2={CENTER} y2={CENTER - RIM_R} />
        </g>
      </svg>
      <span>{label}</span>
    </span>
  );
}
