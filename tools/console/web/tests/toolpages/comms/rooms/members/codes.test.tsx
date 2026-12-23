// Join codes: time left, never a whole code on a row, and the new one kept until Done.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { JoinCode, RoomHead, RoomsListing } from "../../../../../src/api/rooms";
import { CodesSection } from "../../../../../src/toolpages/comms/rooms/members/codes/CodesSection";
import {
  maskedCode,
  timeLeft,
} from "../../../../../src/toolpages/comms/rooms/members/codes/codeWords";
import { newCodes } from "../../../../../src/toolpages/comms/rooms/members/codes/newCode";

const reads = vi.hoisted(() => ({ part: {} }));

vi.mock("../../../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ dispatch: () => {} }),
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomPart: () => reads.part,
}));

const NOW = Date.parse("2026-12-21T12:00:00Z");
const after = (ms: number) => new Date(NOW + ms).toISOString();
const MINUTE = 60_000;

const render = () =>
  renderToStaticMarkup(
    <CodesSection
      room={{ id: "r", you: { key: "me", role: "owner", canAct: { invite: true } } } as RoomHead}
      listing={{} as RoomsListing}
      refreshList={() => {}}
      unread={null}
      blockedWhy={null}
      ownerBlockedWhy={null}
      now={NOW}
    />,
  );

describe("join codes", () => {
  it.each<[string, string | null]>([
    [after(1392 * MINUTE), "23 h 12 min left"],
    [after(48 * MINUTE), "48 min left"],
    [after(MINUTE - 1), "under a minute left"],
    [after(0), null],
    ["", "? couldn't check when it expires"],
  ])("time left of %s", (expiresAt, words) => {
    expect(timeLeft(expiresAt, NOW)).toBe(words);
  });

  it("never shows a whole code on a row", () => {
    expect(maskedCode({ publicPart: "R4T9P-K7Q4MZ" })).toBe("R4T9P-······");
    const code = {
      id: "c",
      author: { key: "me" },
      publicPart: "R4T9P",
      expiresAt: after(MINUTE),
      uses: null,
    } as unknown as JoinCode;
    reads.part = { data: { codes: [code] }, error: null };
    const html = render();
    expect(html).toContain("R4T9P-······");
    expect(html).toContain("by you · 1 min left");
  });

  it("shows the new code until Done takes it out of memory", () => {
    reads.part = { data: { codes: [] }, error: null };
    newCodes.set("r", { code: "R4T9P-K7Q4MZ", codeId: "c", publicPart: "R4T9P", expiresAt: "" });
    expect(render()).toContain("R4T9P-K7Q4MZ");
    expect(render()).not.toContain("Make a code");
    newCodes.clear("r");
    expect(render()).not.toContain("K7Q4MZ");
    expect(render()).toContain("No active codes.");
  });
});
