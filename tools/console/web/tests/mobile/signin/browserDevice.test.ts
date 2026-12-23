// A plain browser pairs once, keeps the device token, and trades it for login keys;
// a revoked token (401) is dropped and the page falls back to signed out.
import { describe, expect, it, vi } from "vitest";
import { UnauthorizedError } from "../../../src/api";
import {
  DEVICE_STORAGE_KEY,
  deviceLoginKey,
  pairBrowser,
  type DeviceApi,
  type DeviceStorage,
} from "../../../src/mobile/signin/browserDevice";

function memoryStorage(initial: Record<string, string> = {}): DeviceStorage {
  const data = new Map(Object.entries(initial));
  return {
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => void data.set(k, v),
    removeItem: (k) => void data.delete(k),
  };
}

function fakeApi(loginKey: DeviceApi["loginKey"]): DeviceApi {
  return { pair: vi.fn(() => Promise.resolve({ token: "dev-1", label: "Pixel" })), loginKey };
}

describe("browser device", () => {
  it("pairs, stores the token, then asks for a login key with it", async () => {
    const api = fakeApi(vi.fn(() => Promise.resolve("key-1")));
    const storage = memoryStorage();
    await pairBrowser("pk", api, storage);
    expect(api.pair).toHaveBeenCalledWith("pk");
    expect(storage.getItem(DEVICE_STORAGE_KEY)).toBe("dev-1");
    expect(await deviceLoginKey(api, storage)).toBe("key-1");
    expect(api.loginKey).toHaveBeenCalledWith("dev-1");
  });

  it("is null without a token and drops a revoked one", async () => {
    const api = fakeApi(() => Promise.reject(new UnauthorizedError()));
    expect(await deviceLoginKey(api, memoryStorage())).toBeNull();
    const storage = memoryStorage({ [DEVICE_STORAGE_KEY]: "dev-1" });
    expect(await deviceLoginKey(api, storage)).toBeNull();
    expect(storage.getItem(DEVICE_STORAGE_KEY)).toBeNull();
  });
});
