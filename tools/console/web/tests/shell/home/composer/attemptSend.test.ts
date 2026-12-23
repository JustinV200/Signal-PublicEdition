// How `attemptSend` words a throw or a 401, and when it shows as pending.
import { describe, expect, it, vi } from "vitest";
import { UnauthorizedError } from "../../../../src/api";
import type { ComposerTarget } from "../../../../src/shell/home/composer/seam";
import { attemptSend } from "../../../../src/shell/home/composer/send/useSend";

const MESSAGE = { kind: "text", text: "hi", stop: false } as const;

function target(send: ComposerTarget["send"]): ComposerTarget {
  const words = { name: "Ops", placeholder: "Message Ops…", isWorking: false };
  return { ...words, offReason: null, draftKey: null, send };
}

const boom = () => new Error("offline");

describe("attemptSend", () => {
  it.each([
    [
      "sync",
      () => {
        throw boom();
      },
    ],
    ["async", () => Promise.reject(boom())],
  ] as [string, ComposerTarget["send"]][])("a throw is a failed send: %s", async (_how, send) => {
    const attempt = await attemptSend(target(send), MESSAGE, vi.fn());
    expect(attempt).toEqual({ kind: "failed", words: "offline" });
  });

  it("a 401 signs out", async () => {
    const send = () => Promise.reject(new UnauthorizedError());
    expect(await attemptSend(target(send), MESSAGE, vi.fn())).toEqual({ kind: "signedOut" });
  });

  it("only a promise shows as pending", async () => {
    const onWait = vi.fn();
    await attemptSend(
      target(() => ({ kind: "sent" })),
      MESSAGE,
      onWait,
    );
    expect(onWait).not.toHaveBeenCalled();
    await attemptSend(
      target(async () => ({ kind: "sent" })),
      MESSAGE,
      onWait,
    );
    expect(onWait).toHaveBeenCalledOnce();
  });
});
