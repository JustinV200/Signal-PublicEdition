// Whether the page runs inside the glasses app's WebView, read off the user
// agent: the app adds APP_AGENT_MARK to it (phase 3 of the mobile design).
// No JavaScript bridge is
// involved; the app only catches navigation to BRIDGE_URL and SIGN_IN_URL.

/** The token the glasses app appends to its WebView's user agent. */
export const APP_AGENT_MARK = "SignalGlassesApp/";

/** One of the two links the app's WebView catches: it opens the native voice bridge screen. */
export const BRIDGE_URL = "signal-app://bridge";

/** The app's WebView catches this too: a signed-out page asks the app to sign it in again. */
export const SIGN_IN_URL = "signal-app://signin";

/**
 * @param userAgent The browser's user agent string.
 * @returns True inside the glasses app, false in any plain browser.
 */
export function isInApp(userAgent: string): boolean {
  return userAgent.includes(APP_AGENT_MARK);
}
