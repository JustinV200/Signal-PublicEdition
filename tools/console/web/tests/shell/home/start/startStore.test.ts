// The New manager store's rules: one POST per press, the id that goes with the form's content,
// what a late reply and a 401 may change, and which endings keep the text.
import { describe, expect, it } from "vitest";
import { UnauthorizedError } from "../../../../src/api";
import { StartStore } from "../../../../src/shell/home/start/startStore";
import { settle, wiredStore } from "./fakeOwnerDaemon";

const DRAFT = { repo: "C:\\repo", prompt: "do the thing", name: "", kind: "code" as const };

function filled() {
  const world = wiredStore();
  world.store.edit(DRAFT);
  return world;
}

describe("StartStore", () => {
  it("sends one POST for a double click and locks the form", async () => {
    const { store, daemon } = filled();
    store.press(() => {});
    store.press(() => {});
    store.edit({ prompt: "changed while out" });
    await settle();
    expect(daemon.posts).toHaveLength(1);
    expect(store.snapshot().draft.prompt).toBe(DRAFT.prompt);
  });

  it("only asks after a lost reply, at once, with the same id", async () => {
    const { store, daemon, press, tick } = filled();
    daemon.failNext("lost_after");
    await press();
    expect(daemon.asked).toEqual(["id1"]);
    expect(store.snapshot().phase).toEqual({ name: "checking", last: "asking" });
    daemon.end("started");
    await tick();
    expect(daemon.posts).toHaveLength(1);
    expect(store.snapshot().phase).toEqual({ name: "started", agent: "s-id1" });
    expect(store.snapshot().draft.prompt).toBe("");
  });

  it.each([
    ["Stop checking", "id1"],
    ["unknown", "id1"],
    ["a refusal", "id1"],
    ["an edit", "id2"],
    ["denied", "id2"],
    ["failed", "id2"],
  ])("after %s the next press uses %s and the text is kept", async (ending, next) => {
    const { store, daemon, press, tick } = filled();
    if (ending === "unknown") daemon.failNext("lost_before");
    // Someone else's window is open, so ours is refused.
    if (ending === "a refusal") daemon.requests.set("other", { state: "asking", content: "" });
    await press();
    if (ending === "denied" || ending === "failed") {
      daemon.end(ending);
      await tick();
    }
    store.stopChecking();
    if (ending === "an edit") store.edit({ prompt: "something else" });
    else expect(store.snapshot().draft).toEqual(DRAFT);
    await press();
    expect(daemon.posts.map((body) => body.request)).toEqual(["id1", next]);
  });

  it("keeps the first form's id when another was pressed in between", async () => {
    const { store, daemon, press } = filled();
    await press(); // A: its window stays open
    store.stopChecking();
    store.edit({ prompt: "B" });
    await press(); // refused, a window is open
    store.edit({ prompt: DRAFT.prompt });
    daemon.end("started"); // Allow in A's window
    await press();
    expect(daemon.posts.map((body) => body.request)).toEqual(["id1", "id2", "id1"]);
    expect(daemon.managers).toEqual(["id1"]);
  });

  it("drops a reply that arrives after Stop checking", async () => {
    const { store, daemon, press } = filled();
    daemon.failNext("late_reply");
    await press();
    store.stopChecking();
    daemon.end("started");
    daemon.deliverLate();
    await settle();
    expect(store.snapshot().phase).toEqual({ name: "form", notice: { end: "stopped" } });
  });

  it("frees the form and signs out on a 401, keeping the text", async () => {
    let signedOut = 0;
    const refuse = () => Promise.reject(new UnauthorizedError());
    const store = new StartStore({
      start: refuse,
      result: refuse,
      startPrivate: refuse,
      newId: () => "id1",
      setTimer: () => () => {},
    });
    store.edit(DRAFT);
    store.press(() => signedOut++);
    await settle();
    expect(signedOut).toBe(1);
    expect(store.snapshot().phase.name).toBe("form");
    expect(store.snapshot().draft).toEqual(DRAFT);
  });
});
