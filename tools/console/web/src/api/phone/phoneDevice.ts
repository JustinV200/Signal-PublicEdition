// The phone door's two device routes, for a plain browser that pairs once and
// then trades its device token for a fresh login key whenever it is signed out
// (the glasses app does the same natively). The device token travels only in
// the X-Console-Device header, never in a URL.
import { errorMessage, fetchOrExplain, UnauthorizedError } from "../client";

const PAIR_PATH = "/api/remote/pair";
const LOGIN_KEY_PATH = "/api/remote/login-key";
const DEVICE_TOKEN_HEADER = "X-Console-Device";
const HTTP_UNAUTHORIZED = 401;

/** POST /api/remote/pair: redeems a `#pair=` key for the device token (shown this once). */
export async function pairDevice(key: string): Promise<{ token: string; label: string }> {
  const response = await fetchOrExplain(PAIR_PATH, {
    method: "POST",
    credentials: "same-origin",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ key }),
  });
  if (!response.ok) throw new Error(await errorMessage(PAIR_PATH, response));
  const body: unknown = await response.json();
  const { token, label } = (body ?? {}) as { token?: unknown; label?: unknown };
  if (typeof token !== "string" || !token) throw new Error("the pairing reply had no token");
  return { token, label: typeof label === "string" ? label : "" };
}

/**
 * POST /api/remote/login-key: a 60 s login key for this device token.
 * Throws UnauthorizedError when the token is unknown or revoked.
 */
export async function requestLoginKey(deviceToken: string): Promise<string> {
  const response = await fetchOrExplain(LOGIN_KEY_PATH, {
    method: "POST",
    credentials: "same-origin",
    headers: { [DEVICE_TOKEN_HEADER]: deviceToken },
  });
  // Not the console token's 401 handling: a dead device token must not clear a live login.
  if (response.status === HTTP_UNAUTHORIZED) throw new UnauthorizedError();
  if (!response.ok) throw new Error(await errorMessage(LOGIN_KEY_PATH, response));
  const body: unknown = await response.json();
  const key = (body as { key?: unknown } | null)?.key;
  if (typeof key !== "string" || !key) throw new Error("the login-key reply had no key");
  return key;
}
