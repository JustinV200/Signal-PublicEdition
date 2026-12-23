// The FULL AUTO badge (spec 7.4): text in the header the whole time local full
// auto is on, so nothing asks before it runs; a room shows its own with props.
// The words carry it; the bolt and the warm fill only repeat them. The switch
// itself is in Settings.
import { useStore } from "../../state";
import styles from "./brand.module.css";

const LOCAL_TITLE = "Full auto is on: nothing asks before it runs";

export interface FullAutoBadgeProps {
  /** Whether to show it; left out, it follows this PC's full auto. */
  on?: boolean;
  title?: string;
  small?: boolean;
}

/** `FULL AUTO` while `on` (by default this PC's full auto); nothing otherwise. */
export function FullAutoBadge({ on, title = LOCAL_TITLE, small = false }: FullAutoBadgeProps = {}) {
  const { state } = useStore();
  if (!(on ?? state.agents.fullAuto)) return null;
  return (
    <span className={small ? `${styles.badge} ${styles.small}` : styles.badge} title={title}>
      <svg className={styles.bolt} viewBox="0 0 16 16" aria-hidden="true">
        <path d="M9.5 1 3 9h4l-1 6 7-8.5H8.5z" fill="currentColor" />
      </svg>
      FULL AUTO
    </span>
  );
}
