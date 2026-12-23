// What a rooms POST resolves to, or throws, for each kind of reply.
import { afterEach, describe, expect, it, vi } from "vitest";
import { RequestError, UnauthorizedError } from "../../../src/api";
import { getShareFile, postRoom, reviewShare } from "../../../src/api/rooms";

const reply = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify(body), { status }));

afterEach(() => vi.unstubAllGlobals());

describe("postRoom", () => {
  it.each([
    [200, { ok: true }, { kind: "done" }],
    [
      200,
      { ok: false, denied: true, timedOut: false, words: "No." },
      { kind: "denied", timedOut: false, words: "No." },
    ],
    [
      200,
      { ok: false, denied: true, timedOut: true, words: "No answer." },
      { kind: "denied", timedOut: true },
    ],
    [
      200,
      { ok: false, denied: true, timedOut: false, words: "Part.", saved: ["invite"], also: [] },
      { kind: "denied", words: "Part.", body: { saved: ["invite"], also: [] } },
    ],
    [409, { error: "Slow.", code: "busy" }, { kind: "refused", code: "busy" }],
    [409, { error: "Busy.", code: "dialog_busy" }, { kind: "refused", code: "dialog_busy" }],
    [501, { error: "Newer.", code: "not_built" }, { kind: "refused", code: "not_built" }],
    [
      502,
      { error: "Down.", code: "daemon_down", fix: "Start it.", command: "uv run" },
      { kind: "refused", code: "daemon_down", words: "Down.", fix: "Start it.", command: "uv run" },
    ],
    [409, { error: "New.", code: "nonsense" }, { kind: "refused", code: "refused" }],
  ])("reads a %i %o", async (status, body, expected) => {
    reply(status, body);
    expect(await postRoom("a", "kick", {})).toMatchObject(expected);
  });

  it("throws on a 401, a dead server, a reply that isn't JSON and one without ok", async () => {
    reply(401, { error: "not signed in" });
    await expect(postRoom("a", "kick", {})).rejects.toBeInstanceOf(UnauthorizedError);
    vi.stubGlobal("fetch", async () => {
      throw new TypeError("Failed to fetch");
    });
    await expect(postRoom("a", "kick", {})).rejects.toThrow("isn't answering");
    vi.stubGlobal("fetch", async () => new Response("<html>", { status: 502 }));
    await expect(postRoom("a", "kick", {})).rejects.toThrow("HTTP 502");
    reply(200, {});
    await expect(postRoom("a", "kick", {})).rejects.toThrow();
  });
});

describe("waiting shares", () => {
  it("reads the review from beside `ok`", async () => {
    const row = { id: "s", name: "a.txt", sha256: "ff", text: "hi" };
    reply(200, { ok: true, ...row });
    expect(await reviewShare("a", "s")).toMatchObject({ kind: "done", review: row });
  });

  it("keeps a refused file's code", async () => {
    reply(409, { error: "Look at the file first.", code: "not_shown" });
    const failed = await getShareFile("a", "s").catch((error: unknown) => error);
    expect(failed).toBeInstanceOf(RequestError);
    expect(failed).toMatchObject({ body: { code: "not_shown" } });
  });
});
