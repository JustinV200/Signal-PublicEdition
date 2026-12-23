// What ending offers in each state, what each yes sends, and what an earlier conversation
// must not offer.
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DmRow, RoomHead } from "../../../../../src/api/rooms";
import { DmSection } from "../../../../../src/toolpages/comms/rooms/settings/dm";
import { offered, send } from "../../../../../src/toolpages/comms/rooms/settings/dm/endWords";
import type { SectionProps } from "../../../../../src/toolpages/comms/rooms/settings/parts";

vi.mock("../../../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ dispatch: () => {} }),
}));

const dm: DmRow = {
  id: "d1",
  person: { name: "Sam", keyShort: "K3F9", label: null, labelText: "", key: "sam-key" },
  state: "open",
  online: true,
  lastSeen: null,
  unread: null,
  folder: false,
  you: false,
  them: false,
  filesFolder: null,
  blocked: false,
  older: [],
} as unknown as DmRow;

const render = (row: DmRow) => {
  const room = { id: row.id, dm: row } as unknown as RoomHead;
  return renderToStaticMarkup(<DmSection {...({ room } as SectionProps)} />);
};

afterEach(() => vi.unstubAllGlobals());

describe("ending a direct message", () => {
  it.each([
    ["open", false, ["end", "block"]],
    ["waiting", false, ["cancel", "block"]],
    ["unknown", false, ["end", "block"]],
    ["ended", false, ["block"]],
    ["open", true, ["end"]],
    ["ended", true, []],
  ] as const)("%s, blocked %s, offers %o", (state, blocked, asks) => {
    expect(offered({ state, blocked })).toEqual(asks);
  });

  it.each([
    ["cancel", false],
    ["end", false],
    ["block", true],
  ] as const)("a yes to %s ends it through dm-end with block %s", async (ask, block) => {
    const post = vi.fn(async () => Response.json({ ok: true, ended: true, blocked: block }));
    vi.stubGlobal("fetch", post);
    await send(ask, "d1");
    const [path, init] = post.mock.calls[0] as unknown as [string, RequestInit];
    expect(path).toBe("/api/rooms/d1/dm-end");
    expect(JSON.parse(String(init.body))).toEqual({ block });
  });

  it("names the person, and offers an earlier conversation nothing but the current one", () => {
    const now = render(dm);
    expect(now).toMatch(/With K3F9 .Sam/);
    expect(now).toContain("Share a folder");
    const earlier = render({ ...dm, state: "ended", current: "d2" });
    expect(earlier).toContain("Open the current one");
    expect(earlier).not.toMatch(/Block|End it|Share a folder/);
  });
});
