// The owner-start call's outcome: only a clean reply for this request reads as started, only a
// 400, 403 or 409 as refused, and everything else as unsure.
import { afterEach, describe, expect, it, vi } from "vitest";
import { ownerStart } from "../../../src/api/agents";

const ID = "0123456789abcdef0123456789abcdef";
const reply = { request: ID, state: "started", reason: null, agent: "s-1", error: "" };

afterEach(() => vi.unstubAllGlobals());

describe("ownerStart", () => {
  it.each<[string, number, unknown, string]>([
    ["a clean reply", 200, reply, "reply"],
    ["another request's reply", 200, { ...reply, request: "f".repeat(32) }, "unsure"],
    ["an unknown state", 200, { ...reply, state: "done" }, "unsure"],
    ["started with no agent", 200, { ...reply, agent: null }, "unsure"],
    ["a refusal", 409, { error: "one window at a time" }, "refused"],
    ["a lost daemon", 502, { error: "timed out" }, "unsure"],
  ])("reads %s as %s", async (_case, status, body, kind) => {
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify(body), { status }));
    const outcome = await ownerStart({ request: ID, repo: "r", prompt: "p", kind: "code" });
    expect(outcome.kind).toBe(kind);
  });
});
