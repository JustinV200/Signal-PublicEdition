// The phone page's wiring of browserDevice to the real api, localStorage and
// the URL: pairing at startup, and the silent re-sign-in. A fresh login key is
// handed over as `#k=<key>`, which state's hashchange retry redeems (the same
// path the glasses app uses), so the store needs no change.
import { pairDevice, requestLoginKey } from "../../api";
import {
  AUTO_SIGN_IN_GAP_MS,
  deviceLoginKey,
  pairBrowser,
  storedDeviceToken,
  type DeviceApi,
} from "./browserDevice";

const api: DeviceApi = { pair: pairDevice, loginKey: requestLoginKey };
const PAIR_FAILED = "Pairing failed";

let lastAttemptAt = 0;

/** Whether this browser holds a device token (false when storage is blocked). */
export function isBrowserPaired(): boolean {
  try {
    return storedDeviceToken(localStorage) !== null;
  } catch {
    return false;
  }
}

/**
 * Pairs this browser when the link carried `#pair=`. Returns the reason in words
 * when pairing failed, else null. Call before rendering.
 */
export async function pairFromLink(pairKey: string | null): Promise<string | null> {
  if (!pairKey) return null;
  try {
    await pairBrowser(pairKey, api, localStorage);
    return null;
  } catch (error) {
    const reason = error instanceof Error ? error.message : "";
    console.error("phone pairing failed", reason);
    return reason ? `${PAIR_FAILED}: ${reason}` : PAIR_FAILED;
  }
}

/**
 * Signs the page in again with the device token: asks for a login key and sets
 * it as the URL hash (replacing the entry, so no history is added). At most once
 * a minute; does nothing without a device token. A server that is down is retried
 * on the next call. If the page is gone by the time the key arrives (`isLive()`
 * false), the key is dropped and the gap reset so the next mount tries again.
 */
export async function signInWithDevice(isLive: () => boolean): Promise<void> {
  const now = Date.now();
  if (now - lastAttemptAt < AUTO_SIGN_IN_GAP_MS) return;
  lastAttemptAt = now;
  try {
    const key = await deviceLoginKey(api, localStorage);
    if (!key) return;
    if (isLive()) location.replace(`#k=${key}`);
    else lastAttemptAt = 0;
  } catch (error) {
    console.error("phone re-sign-in failed", error instanceof Error ? error.message : "");
  }
}
