// The phone's Look block on Home (plan D14): the desktop's theme switcher and
// High contrast switch (look's LookSwitcher, the same POST
// /api/settings/appearance), collapsed under its label like the devices, so
// a pick restyles the phone at once and is saved as the phone's own look.
import { LookSwitcher } from "../../look";
import styles from "./home.module.css";

/** The collapsed look block. */
export function LookBlock() {
  return (
    <details>
      <summary className={styles.devicesHead}>
        <span className="hud-label">Look</span>
        <span className={styles.quiet}>theme and High contrast</span>
      </summary>
      <div className={styles.look}>
        <LookSwitcher />
      </div>
    </details>
  );
}
