// Voice's `Phone mic and glasses` row: inside the glasses app only, a plain
// link to signal-app://bridge, which the app's WebView catches to open its
// native bridge screen. In a plain browser the link would go nowhere, so it
// isn't shown.
import { Mark } from "../../ui";
import { BRIDGE_URL, isInApp } from "./appAgent";
import styles from "./voice.module.css";

/**
 * The row, or nothing outside the app.
 *
 * @param userAgent The user agent to judge by; the browser's own by default.
 */
export function BridgeLink({ userAgent = navigator.userAgent }: { userAgent?: string }) {
  if (!isInApp(userAgent)) return null;
  return (
    <a className={styles.bridge} href={BRIDGE_URL}>
      <span>Phone mic and glasses</span>
      <Mark shape="triangle" />
    </a>
  );
}
