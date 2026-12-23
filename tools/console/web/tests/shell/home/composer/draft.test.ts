// When a box keeps or loses its draft: a room's is locked while sending, gets
// its result back even off screen, and never retries something it doesn't show.
import { describe, expect, it, vi } from "vitest";
import { boxFor, createBox } from "../../../../src/shell/home/composer/draft/boxStore";
import type { BoxStore } from "../../../../src/shell/home/composer/draft/boxStore";
import { editPatch, pickPatch } from "../../../../src/shell/home/composer/draft/rules";
import type { ComposerTarget, SendOutcome } from "../../../../src/shell/home/composer/seam";
import { sendFrom } from "../../../../src/shell/home/composer/send/useSend";
import { ROWS } from "./fixture";

const picked = { row: ROWS.find((row) => row.name === "ponytail")!, line: "Runs Yours" };
const message = { kind: "text", text: "/ponytail go", stop: false } as const;
const failure = { words: "offline", retry: message };

function target(send: ComposerTarget["send"], offReason: string | null = null): ComposerTarget {
  const words = { name: "Ops", placeholder: "Message Ops…", isWorking: false };
  return { ...words, offReason, draftKey: "ops:chat", send };
}

/** A box holding a picked skill's draft. */
function filled(box: BoxStore = createBox()): BoxStore {
  box.set({ draft: message.text, picked });
  return box;
}

describe("a finished send", () => {
  it("sent clears the box", async () => {
    const box = filled();
    await sendFrom(
      box,
      target(async () => ({ kind: "sent" })),
      message,
    );
    expect(box.get()).toEqual({ draft: "", picked: null, problem: null, pending: false });
  });

  it("sent leaves what was typed while it was out", async () => {
    const box = filled();
    const send = async (): Promise<SendOutcome> => {
      box.set({ draft: "the next thing" });
      return { kind: "sent" };
    };
    await sendFrom(box, target(send), message);
    expect(box.get()).toMatchObject({ draft: "the next thing", pending: false });
  });

  it.each([
    [
      "refused",
      async (): Promise<SendOutcome> => ({ kind: "kept", words: "Owner only" }),
      { words: "Owner only", retry: null },
    ],
    ["cancelled", async (): Promise<SendOutcome> => ({ kind: "kept", words: null }), null],
    ["failed", () => Promise.reject(new Error("offline")), failure],
  ])("%s keeps the draft and the pick", async (_how, send, problem) => {
    const box = filled();
    await sendFrom(box, target(send), message);
    expect(box.get()).toEqual({ draft: message.text, picked, problem, pending: false });
  });

  it("lands in its own key's box after another key is shown", async () => {
    let fail: (why: Error) => void = () => {};
    const slow = () => new Promise<SendOutcome>((_resolve, reject) => (fail = reject));
    const leave = boxFor("a:chat").subscribe(vi.fn());
    const sending = sendFrom(filled(boxFor("a:chat")), target(slow), message);
    leave();
    boxFor("b:chat").set({ draft: "other" });
    fail(new Error("offline"));
    await sending;
    expect(boxFor("a:chat").get()).toMatchObject({ draft: message.text, problem: failure });
    expect(boxFor("b:chat").get()).toMatchObject({ draft: "other", problem: null });
  });

  it("an empty box nobody shows is dropped, and a draft is not", () => {
    const first = boxFor("c:chat");
    first.subscribe(vi.fn())();
    expect(boxFor("c:chat")).not.toBe(first);
    const kept = filled(boxFor("d:chat"));
    kept.subscribe(vi.fn())();
    expect(boxFor("d:chat")).toBe(kept);
  });
});

describe("changing the box", () => {
  const failed = { draft: message.text, picked, problem: failure, pending: false };

  it.each([
    ["an edit in a room", editPatch(failed, "/ponytail go now", false), null],
    ["a pick in a room", pickPatch(failed, "/notes go", null, false), null],
    ["an edit on Home", editPatch(failed, "x", true), null],
    ["a pick on Home", pickPatch(failed, "/notes go", null, true), failure],
  ])("%s: the failure afterwards", (_how, patch, problem) => {
    expect({ ...failed, ...patch }.problem).toEqual(problem);
  });

  it("a locked box ignores edits and picks, and Home is never locked", () => {
    const sending = { ...failed, problem: null, pending: true };
    expect(editPatch(sending, "third", false)).toBeNull();
    expect(pickPatch(sending, "/notes ", null, false)).toBeNull();
    expect(editPatch(sending, "third", true)).toMatchObject({ draft: "third" });
  });

  it("an off room sends nothing", async () => {
    const send = vi.fn();
    const box = filled();
    expect(await sendFrom(box, target(send, "No member is reachable"), message)).toBeNull();
    expect(send).not.toHaveBeenCalled();
    expect(box.get().draft).toBe(message.text);
  });

  it("Home keeps text typed after a chat send, which never locks", async () => {
    const box = filled();
    const seen: boolean[] = [];
    box.subscribe(() => seen.push(box.get().pending));
    await sendFrom(
      box,
      target(() => ({ kind: "sent" })),
      message,
    );
    box.set(editPatch(box.get(), "next", true)!);
    expect(box.get().draft).toBe("next");
    expect(seen).not.toContain(true);
  });
});
