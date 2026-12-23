// The phone's room box: no ending loses the text or leaves it locked, one press is one POST,
// and a page Android drops comes back with its draft and never sends it by itself.
import { beforeEach, describe, expect, it, vi } from "vitest";

const posts = vi.hoisted(() => ({ sendChat: vi.fn() }));
vi.mock("../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  sendChat: posts.sendChat,
}));

const UNSURE = "This may have gone through. Check before you try again.";
const storage = new Map<string, string>();
vi.stubGlobal("localStorage", {
  getItem: (key: string) => storage.get(key) ?? null,
  setItem: (key: string, value: string) => void storage.set(key, value),
  removeItem: (key: string) => void storage.delete(key),
});

/** A page that has just loaded: nothing in memory, only what storage kept. */
async function loadPage() {
  vi.resetModules();
  // Only the parts the box uses: loading all of rooms' screens for each test ran past the
  // time limit on a busy PC. Set again per page, so every part shares that page's classes.
  vi.doMock("../../../src/rooms", async () => ({
    ...(await import("../../../src/rooms/live/held")),
    ...(await import("../../../src/rooms/act/settle")),
    refreshThread: vi.fn(),
  }));
  return import("../../../src/mobile/rooms/sendRoom");
}

const done = { kind: "done", data: {} };
const refused = (code: string, words: string) => ({
  kind: "refused",
  code,
  words,
  fix: "",
  command: "",
  body: {},
});

beforeEach(() => {
  storage.clear();
  posts.sendChat.mockReset();
});

describe("sendRoom", () => {
  it.each<[string, () => Promise<unknown>, string, string | null]>([
    ["refused", async () => refused("forbidden", "No."), "Not sent: No.", null],
    ["a 429", async () => refused("busy", "Too fast."), "Not sent: Too fast.", null],
    ["unsure", async () => refused("daemon_timeout", "slow"), UNSURE, null],
    ["no answer", async () => Promise.reject(new Error("offline")), UNSURE, null],
    [
      "a 401",
      // The reloaded page has its own copy of the class.
      async () => {
        const { UnauthorizedError } = await import("../../../src/api/client");
        throw new UnauthorizedError();
      },
      "Not sent: sign in again.",
      "signedOut",
    ],
  ])("keeps the text and unlocks after %s", async (_name, answer, words, ended) => {
    const box = await loadPage();
    posts.sendChat.mockImplementationOnce(answer);
    box.editDraft("a", "hello");
    expect(await box.sendRoom("a")).toBe(ended);
    expect(box.draftOf("a")).toEqual({ text: "hello", isSending: false, words });
    // The next press is the only thing that sends again, and it sends once.
    posts.sendChat.mockResolvedValueOnce(done);
    await box.sendRoom("a");
    expect(posts.sendChat).toHaveBeenCalledTimes(2);
    expect(box.draftOf("a").text).toBe("");
    expect(storage.size).toBe(0);
  });

  it("sends one POST for two presses and empties only that room's box", async () => {
    const box = await loadPage();
    let resolve: (reply: unknown) => void = () => {};
    posts.sendChat.mockReturnValueOnce(new Promise((settled) => (resolve = settled)));
    box.editDraft("a", "hello");
    box.editDraft("b", "other");
    const first = box.sendRoom("a");
    await box.sendRoom("a");
    box.editDraft("a", "typed over");
    expect(box.draftOf("a")).toMatchObject({ text: "hello", isSending: true });
    resolve(done);
    await first;
    expect(posts.sendChat).toHaveBeenCalledTimes(1);
    expect(box.draftOf("a").text).toBe("");
    expect(box.draftOf("b").text).toBe("other");
  });

  it.each<[string, () => Promise<unknown>]>([
    ["mid-send", () => new Promise(() => {})],
    ["after an unsure answer", async () => refused("daemon_error", "boom")],
  ])("says it may have gone when the page is dropped %s", async (_name, answer) => {
    const before = await loadPage();
    posts.sendChat.mockImplementationOnce(answer);
    before.editDraft("a", "hello");
    void before.sendRoom("a");
    await new Promise((resolve) => setTimeout(resolve, 0));
    const after = await loadPage();
    expect(after.draftOf("a")).toEqual({ text: "hello", isSending: false, words: UNSURE });
    expect(posts.sendChat).toHaveBeenCalledTimes(1);
  });

  it("keeps the doubt of an unsure send through a later refusal", async () => {
    const before = await loadPage();
    posts.sendChat.mockResolvedValueOnce(refused("daemon_timeout", "slow"));
    posts.sendChat.mockResolvedValueOnce(refused("busy", "Too fast."));
    before.editDraft("a", "hello");
    await before.sendRoom("a");
    await before.sendRoom("a");
    expect(before.draftOf("a").words).toBe(UNSURE);
    const after = await loadPage();
    expect(after.draftOf("a")).toEqual({ text: "hello", isSending: false, words: UNSURE });
  });

  it("sends nothing over the daemon's limit, and works with storage blocked", async () => {
    const box = await loadPage();
    const blocked = () => {
      throw new Error("blocked");
    };
    const kept = globalThis.localStorage;
    vi.stubGlobal("localStorage", { getItem: blocked, setItem: blocked, removeItem: blocked });
    box.editDraft("a", "é".repeat(9000));
    await box.sendRoom("a");
    expect(box.draftOf("a").words).toContain("too long");
    expect(posts.sendChat).not.toHaveBeenCalled();
    vi.stubGlobal("localStorage", kept);
  });
});
