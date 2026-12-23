// The header brand (plan D15): the radar icon next to "Signal". The icon is
// the console favicon's shape (public/favicon.svg: ring, sweep wedge, centre
// disc) drawn inline in currentColor, so each theme and High contrast colour
// it; the favicon file itself has fixed colours for the browser tab.
import styles from "./brand.module.css";

// The brand reads "Signal" (D15); the window title keeps "Signal console".
const BRAND_NAME = "Signal";

/** The radar mark and the app name, for the desktop header and the phone's top line. */
export function HeaderBrand() {
  return (
    <span className={styles.brand}>
      <svg className={styles.mark} viewBox="0 0 32 32" aria-hidden="true">
        <circle cx="16" cy="16" r="12" fill="none" stroke="currentColor" strokeWidth="2" />
        <path d="M16 16 L16 4 A12 12 0 0 1 26.39 10 Z" fill="currentColor" fillOpacity="0.5" />
        <circle cx="16" cy="16" r="3" fill="currentColor" />
      </svg>
      {BRAND_NAME}
    </span>
  );
}
