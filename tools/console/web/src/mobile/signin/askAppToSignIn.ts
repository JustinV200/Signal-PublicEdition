// The signed-out phone page's ask to the glasses app: sign this page in again.
// Used by PhoneSignIn's in-app view; the app side is tools/glasses
// webview/ConsoleWebClient.kt.
import { SIGN_IN_URL } from "../voice";

// Any /api/ path's 401 counts for the app; state is the page's usual read.
const STATE_PATH = "/api/state";

/** Asks the app to sign in again: the SIGN_IN_URL link, and an API call whose 401 it also sees. */
export function askAppToSignIn(): void {
  location.href = SIGN_IN_URL;
  // A bare GET with no token: the guard answers 401, which the app's WebView
  // client watches for. Not the api client's getState, whose 401 handling
  // clears the token and could wipe one a sign-in has just stored. A GET needs
  // no Origin, and Serve adds the Tailscale identity, so the door judges it as
  // the page's own call. The answer itself doesn't matter, so it's dropped.
  fetch(STATE_PATH, { credentials: "same-origin" }).catch(() => undefined);
}
