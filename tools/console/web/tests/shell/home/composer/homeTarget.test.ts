// Home's Send: chat text goes to the shown agent, a command goes to the command
// route, and a refusal keeps the draft with its words.
import { afterEach, describe, expect, it, vi } from "vitest";
import { homeDraftKey, homeSend } from "../../../../src/shell/home/composer/home/useHomeTarget";
import type { CommandMessage } from "../../../../src/shell/home/composer/seam";
import { ROWS } from "./fixture";

const AGENT = "main-0001";
const skill = ROWS.find((row) => row.name === "ponytail")!;
const command: CommandMessage = {
  kind: "command",
  text: "/ponytail go",
  name: "ponytail",
  args: "go",
  row: skill,
};

function context(agentId: string | null = AGENT) {
  const sender = { send: vi.fn(async () => {}), retry: vi.fn() };
  return { shown: null, agentId, sender, dispatch: vi.fn() } as unknown as Parameters<
    typeof homeSend
  >[1];
}

/** Stubs fetch with one reply and returns the spy, to read what was posted. */
function stubReply(status: number, body: unknown) {
  const spy = vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => vi.unstubAllGlobals());

describe("homeDraftKey", () => {
  it("gives each private job its own box, apart from Home's shared one", () => {
    expect(homeDraftKey(false, AGENT)).toBeNull();
    expect(homeDraftKey(true, "s-1")).not.toBeNull();
    expect(homeDraftKey(true, "s-1")).not.toBe(homeDraftKey(true, "s-2"));
  });
});

describe("homeSend", () => {
  it("text goes to the shown agent and returns at once, with stop passed on", () => {
    const ctx = { ...context(), shown: "mgr-1" };
    expect(homeSend({ kind: "text", text: "hi", stop: true }, ctx)).toEqual({ kind: "sent" });
    expect(ctx.sender.send).toHaveBeenCalledWith("hi", { agent: "mgr-1", stop: true });
  });

  it("a command posts the picked source", async () => {
    const spy = stubReply(200, { id: "cmd-1" });
    expect(await homeSend(command, context())).toEqual({ kind: "sent" });
    const [, init] = spy.mock.calls[0] as unknown as [string, RequestInit];
    expect(JSON.parse(init.body as string)).toEqual({
      agent: AGENT,
      name: "ponytail",
      args: "go",
      source: skill.path,
    });
  });

  it("a refusal keeps the draft with the server's words", async () => {
    stubReply(409, { error: "Unknown command." });
    const outcome = await homeSend(command, context());
    expect(outcome).toMatchObject({ kind: "kept", words: expect.stringContaining("Unknown") });
  });

  it("no running main refuses without a request", async () => {
    const spy = stubReply(200, {});
    const outcome = await homeSend(command, context(null));
    expect(outcome).toMatchObject({ kind: "kept", words: expect.stringContaining("Main isn't") });
    expect(spy).not.toHaveBeenCalled();
  });
});
