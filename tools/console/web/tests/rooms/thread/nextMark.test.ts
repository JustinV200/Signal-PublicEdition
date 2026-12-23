// Read marks: only a visible message of someone else's with text, only further down, the same
// one again for a late message, and never faster than once a second or out of sight.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createMarkSender } from "../../../src/rooms/thread/read/markSender";
import { nextMark } from "../../../src/rooms/thread/read/nextMark";

const theirs = (hash: string) => ({ hash, mine: false, text: "hi" });
const messages = [
  theirs("a"),
  theirs("b"),
  { hash: "mine", mine: true, text: "hi" },
  theirs("reply"),
  { hash: "question", mine: false, text: null },
];

describe("nextMark", () => {
  it.each<[string, string[], string | null, boolean, string | null]>([
    ["only yours in view", ["mine"], null, false, null],
    ["a newer one off screen", ["a"], null, false, "a"],
    ["nothing further down than last time", ["a", "b"], "b", false, null],
    ["a question under a reply", ["reply", "question"], "a", false, "reply"],
    ["a late message", ["b"], "b", true, "b"],
    ["a late message with a newer one in view", ["b", "reply"], "b", true, "reply"],
    ["a late message, the last one sent off screen", ["a"], "b", true, null],
  ])("with %s", (_name, visible, lastSent, isLateWaiting, expected) => {
    const input = { messages, visible: new Set(visible), lastSent, isLateWaiting };
    expect(nextMark(input)).toBe(expected);
  });
});

describe("createMarkSender", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  const start = (send = vi.fn<(hash: string) => Promise<void>>(async () => {})) => {
    const page = { canSee: true };
    return { send, page, sender: createMarkSender({ send, canSend: () => page.canSee }) };
  };
  const sent = (send: ReturnType<typeof start>["send"]) => send.mock.calls.map(([hash]) => hash);

  it("sends once a second, and only what can be seen", () => {
    const { send, page, sender } = start();
    page.canSee = false;
    sender.show(messages, new Set(["a"]));
    expect(sent(send)).toEqual([]);
    page.canSee = true;
    sender.flush();
    sender.show(messages, new Set(["a", "b"]));
    sender.show(messages, new Set(["a", "b", "reply"]));
    expect(sent(send)).toEqual(["a"]);
    vi.advanceTimersByTime(1000);
    expect(sent(send)).toEqual(["a", "reply"]);
  });

  it("sends the same mark once more when unread rises, not when it stays", () => {
    const { send, sender } = start();
    sender.show(messages, new Set(["b"]));
    vi.advanceTimersByTime(1000);
    sender.setUnread(1);
    vi.advanceTimersByTime(1000);
    sender.setUnread(1);
    vi.advanceTimersByTime(5000);
    expect(sent(send)).toEqual(["b", "b"]);
  });

  it("sends a failed mark again at the next look, not by itself", async () => {
    const { send, sender } = start();
    send.mockRejectedValueOnce(new Error("busy"));
    sender.show(messages, new Set(["b"]));
    await vi.advanceTimersByTimeAsync(5000);
    expect(sent(send)).toEqual(["b"]);
    sender.flush();
    expect(sent(send)).toEqual(["b", "b"]);
  });

  it("returns to the last accepted mark when two sends that overlap both fail", async () => {
    const fails: (() => void)[] = [];
    const { send, sender } = start(
      vi.fn(() => new Promise<void>((_done, fail) => fails.push(() => fail(new Error("busy"))))),
    );
    sender.show(messages, new Set(["a"]));
    await vi.advanceTimersByTimeAsync(1000);
    sender.show(messages, new Set(["a", "reply"]));
    fails.forEach((fail) => fail());
    await vi.advanceTimersByTimeAsync(1000);
    sender.show(messages, new Set(["a"]));
    expect(sent(send)).toEqual(["a", "reply", "a"]);
  });

  it("isn't held back when the computer's clock is set back", () => {
    const { send, sender } = start();
    sender.show(messages, new Set(["a"]));
    vi.advanceTimersByTime(2000);
    vi.setSystemTime(Date.now() - 3_600_000);
    sender.show(messages, new Set(["a", "b"]));
    expect(sent(send)).toEqual(["a", "b"]);
  });

  it("sends nothing after close", () => {
    const { send, sender } = start();
    sender.show(messages, new Set(["a"]));
    sender.show(messages, new Set(["b"]));
    sender.close();
    vi.advanceTimersByTime(5000);
    expect(sent(send)).toEqual(["a"]);
  });
});
