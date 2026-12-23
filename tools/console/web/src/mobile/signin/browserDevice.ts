// A plain phone browser's device pairing: pair once from `#pair=<key>`, keep
// the device token in localStorage, and trade it for a fresh login key whenever
// the page is signed out. Pure apart from the injected api and storage. The
// token is never logged or rendered.
import { UnauthorizedError } from "../../api";

export const DEVICE_STORAGE_KEY = "signal.phoneDevice";
/** The server's lockout counts failures, so at most one automatic attempt a minute. */
export const AUTO_SIGN_IN_GAP_MS = 60_000;

/** The two device routes (api's pairDevice and requestLoginKey in the page). */
export interface DeviceApi {
  pair: (key: string) => Promise<{ token: string; label: string }>;
  loginKey: (deviceToken: string) => Promise<string>;
}

/** The slice of localStorage used here. */
export type DeviceStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

/** The stored device token, or null (also when storage is blocked). */
export function storedDeviceToken(storage: DeviceStorage): string | null {
  try {
    return storage.getItem(DEVICE_STORAGE_KEY);
  } catch {
    return null;
  }
}

/** Pairs this browser with a `#pair=` key and stores the device token. Throws the server's reason. */
export async function pairBrowser(
  pairKey: string,
  api: DeviceApi,
  storage: DeviceStorage,
): Promise<string> {
  const { token } = await api.pair(pairKey);
  storage.setItem(DEVICE_STORAGE_KEY, token);
  return token;
}

/**
 * A fresh login key from the stored device token; null when there is no token or
 * the server no longer knows it (revoked: the token is removed). Other errors
 * (server down) propagate.
 */
export async function deviceLoginKey(
  api: DeviceApi,
  storage: DeviceStorage,
): Promise<string | null> {
  const token = storedDeviceToken(storage);
  if (!token) return null;
  try {
    return await api.loginKey(token);
  } catch (error) {
    if (!(error instanceof UnauthorizedError)) throw error;
    storage.removeItem(DEVICE_STORAGE_KEY);
    return null;
  }
}
