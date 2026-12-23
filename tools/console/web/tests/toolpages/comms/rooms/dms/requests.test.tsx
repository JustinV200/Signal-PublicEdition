// A message request: it names the person by key, and nothing is sent by drawing it.
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { blockPerson, openDm } from "../../../../../src/api/rooms";
import type { DmRequest } from "../../../../../src/api/rooms";
import { RequestActions } from "../../../../../src/toolpages/comms/rooms/dms/RequestActions";

vi.mock("../../../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ dispatch: () => {} }),
}));

const request: DmRequest = {
  person: { name: "Sam", keyShort: "K3F9", label: null, labelText: "", key: "sam-key" },
  room: { id: "r1", name: "Website project" },
  at: null,
} as unknown as DmRequest;

afterEach(() => vi.unstubAllGlobals());

describe("message requests", () => {
  it("offers Accept and Block, and sends nothing until one is pressed", () => {
    const post = vi.fn();
    vi.stubGlobal("fetch", post);
    const html = renderToStaticMarkup(<RequestActions request={request} />);
    expect(html).toContain("Accept");
    expect(html).toContain("Block");
    expect(post).not.toHaveBeenCalled();
  });

  it.each([
    ["Accept", () => openDm("sam-key"), "/api/rooms/dm", { member: "sam-key" }],
    [
      "Block",
      () => blockPerson("sam-key", true),
      "/api/rooms/dm-block",
      { member: "sam-key", on: true },
    ],
  ])("%s posts to %s", async (_word, call, path, body) => {
    const post = vi.fn(async () => Response.json({ ok: true }));
    vi.stubGlobal("fetch", post);
    await call();
    const [sent, init] = post.mock.calls[0] as unknown as [string, RequestInit];
    expect(sent).toBe(path);
    expect(JSON.parse(String(init.body))).toEqual(body);
  });
});
