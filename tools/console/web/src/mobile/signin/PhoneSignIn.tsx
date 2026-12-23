// The phone page's signed-out state. `console open` means nothing on a phone,
// so it never shows the desktop's command block:
// - inside the glasses app, the app signs the page in again by itself (a 401
//   on the door, or this page going to SIGN_IN_URL, makes it fetch a new
//   login key and load it as `#k=`, which state's hashchange retry redeems).
//   The page says so, and only says to restart the app if that hasn't worked
//   after a while;
// - in a plain phone browser, a paired browser signs itself in again with its
//   device token (browserSignIn); an unpaired one needs a pairing or preview link.
import { useEffect, useState } from "react";
import { NOT_SIGNED_IN } from "../../api";
import { asSentence } from "../../signin";
import { APP_NAME } from "../../status";
import { isInApp } from "../voice";
import { askAppToSignIn } from "./askAppToSignIn";
import { isBrowserPaired, signInWithDevice } from "./browserSignIn";
import styles from "./signin.module.css";

// The app lets one automatic sign-in through a minute (its ReSignInGate), so
// asking a little less often than that never hits its gate.
const APP_RETRY_MS = 65_000;
// Two asks have had their minute by then.
const STILL_OUT_AFTER_MS = 2 * APP_RETRY_MS + 10_000;
const SIGNING_IN = "Signing in again…";
const STILL_OUT = "Still signed out: swipe the app away and open it again.";

/** Inside the app: "Signing in again…", asking again every APP_RETRY_MS. */
function AppSignIn() {
  const [isStillOut, setIsStillOut] = useState(false);
  useEffect(() => {
    askAppToSignIn();
    const retry = window.setInterval(askAppToSignIn, APP_RETRY_MS);
    const giveUp = window.setTimeout(() => setIsStillOut(true), STILL_OUT_AFTER_MS);
    return () => {
      window.clearInterval(retry);
      window.clearTimeout(giveUp);
    };
  }, []);
  return <div className="warn-cause">{isStillOut ? STILL_OUT : SIGNING_IN}</div>;
}

/** In a phone browser: tries the device token at once, shows the server's reason and the way in. */
function BrowserSignIn({ reason }: { reason: string | null }) {
  useEffect(() => {
    let live = true;
    void signInWithDevice(() => live);
    return () => {
      live = false;
    };
  }, []);
  return (
    <>
      {/* Worded and bold; the warning colour only repeats it. */}
      <div className="warn-cause">{asSentence(reason ?? NOT_SIGNED_IN)}</div>
      <div>
        On the PC, run <code>console phone link</code>, then open the new link on this phone.
      </div>
      {!isBrowserPaired() && (
        <div>
          To stay signed in, pair this browser: on the PC run <code>console phone pair</code> and
          open its link here.
        </div>
      )}
    </>
  );
}

/**
 * Shown whenever the phone door answers 401.
 *
 * @param reason The server's sign-out reason (the store's `signOutReason`).
 * @param userAgent The user agent to judge app or browser by; the browser's own by default.
 */
export function PhoneSignIn({
  reason,
  userAgent = navigator.userAgent,
}: {
  reason: string | null;
  userAgent?: string;
}) {
  return (
    <div className={`frame view ${styles.signIn}`}>
      <div className="hud-label">{APP_NAME}</div>
      {isInApp(userAgent) ? <AppSignIn /> : <BrowserSignIn reason={reason} />}
    </div>
  );
}
