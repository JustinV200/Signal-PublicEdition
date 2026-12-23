// Public entry point of the Rooms notifications: the shell's listener, and the Advanced
// slot's permission line.
import { useEffect, useState } from "react";
import { Button } from "../../../../ui";
import styles from "../rooms.module.css";

export { useRoomNotices } from "./useRoomNotices";

const WORDS: Record<NotificationPermission, string> = {
  granted: "allowed",
  denied: "blocked by the browser: allow them in the window's site settings",
  default: "not asked yet",
};

// `globalThis`: the page is also rendered where there is no window.
const readPermission = () => globalThis.Notification?.permission;

export function NotifyLine() {
  const [permission, setPermission] = useState(readPermission);
  // The owner changes it in the window's site settings, then comes back.
  useEffect(() => {
    const read = () => setPermission(readPermission());
    window.addEventListener("focus", read);
    return () => window.removeEventListener("focus", read);
  }, []);
  // Only ever on a press.
  const ask = () => {
    window.Notification.requestPermission().then(setPermission, (error: unknown) =>
      console.error("couldn't ask to show notifications", error),
    );
  };
  return (
    <>
      <span>{permission ? WORDS[permission] : "this browser can't show them"}</span>
      {permission === "default" && <Button onClick={ask}>Turn on</Button>}
      <span className={styles.ownLine}>
        They show while this window is open, even minimised. Nothing can be approved from one.
      </span>
    </>
  );
}
