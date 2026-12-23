// The mail filter's storage: saved and read back by a fresh load, blocked storage reads as
// everything, subscribers hear a save, and the frame's activity filter is stable.
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

const load = async () => {
  vi.resetModules();
  return import("../../../../src/toolpages/comms/mail/filter/filterStore");
};

// The first load of this large module graph is slow; doing it here keeps that cost out of the timed test.
beforeAll(async () => void (await load()), 30_000);

afterEach(() => vi.unstubAllGlobals());

describe("filterStore", () => {
  it("remembers a save, survives blocked storage, notifies and gives the frame a stable filter", async () => {
    const data = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => data.get(key) ?? null,
      setItem: (key: string, value: string) => void data.set(key, value),
    });
    const store = await load();
    const heard = vi.fn();
    store.subscribeMailFilter(heard);
    expect(store.mailActivityFilter.current()).toBeNull();
    store.saveMailFilter({ account: "personal", direction: "out" });
    expect(heard).toHaveBeenCalledOnce();
    const first = store.mailActivityFilter.current();
    expect(first?.words).toBe("personal · sent");
    expect(store.mailActivityFilter.current()).toBe(first);

    expect((await load()).readMailFilter()).toEqual({ account: "personal", direction: "out" });

    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("blocked");
      },
    });
    expect((await load()).readMailFilter()).toEqual({ account: null, direction: "both" });
  });
});
