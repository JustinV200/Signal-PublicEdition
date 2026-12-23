// A second press must not vote on the person who moves into place, and an invite that didn't
// arrive isn't said to have been sent.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { JoinRequest, RoomHead } from "../../../../../src/api/rooms";
import { voteOnJoin } from "../../../../../src/api/rooms";
import { RequestCard } from "../../../../../src/toolpages/comms/rooms/votes";
import { InviteLine } from "../../../../../src/toolpages/comms/rooms/votes/useInvite";
import { clockHold, GIVE_UP_MS } from "../../../../../src/toolpages/comms/rooms/votes/voteHold";
import type { VoteHold } from "../../../../../src/toolpages/comms/rooms/votes/voteHold";

const clicks = vi.hoisted(() => [] as { label: string; isOff: boolean; press(): void }[]);

vi.mock("../../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  voteOnJoin: vi.fn(async () => ({ kind: "done" })),
}));
vi.mock("../../../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ dispatch: () => {} }),
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomPart: () => ({ data: null, error: null }),
  refreshRoom: () => {},
}));
// Buttons record what a click would do, and whether they're off.
vi.mock("../../../../../src/ui", async (original) => ({
  ...(await original<object>()),
  Button: (props: { children: unknown; offReason?: string; onClick(): void }) => {
    const label = [props.children].flat().join("");
    clicks.push({ label, isOff: Boolean(props.offReason), press: props.onClick });
    return <button type="button">{label}</button>;
  },
}));

const request = (id: string) =>
  ({
    id,
    joiner: { key: id, keyShort: id, keyFull: id, name: null, label: null },
    via: "code",
    at: null,
    codePublic: null,
    inviter: null,
    approved: [],
    waitingOn: [],
    youCanVote: true,
    youCanOverride: false,
  }) as unknown as JoinRequest;

const [priya, dana] = [request("priya"), request("dana")];
const room = { id: "two", you: { key: "you" }, requests: [priya, dana] } as unknown as RoomHead;

const approves = (card: JoinRequest) => {
  clicks.length = 0;
  const html = renderToStaticMarkup(
    <RequestCard room={room} request={card} now={0} blockedWhy={null} refreshList={() => {}} />,
  );
  return { html, button: clicks.find((click) => click.label === "Approve")! };
};

describe("a vote's hold", () => {
  it("sends one vote for two presses, the first person's, until the data shows it", async () => {
    const first = approves(priya).button;
    first.press();
    first.press();
    // The reply is in, the room not yet read again: neither card can send.
    await new Promise((done) => setTimeout(done, 0));
    const same = approves(priya);
    const next = approves(dana);
    expect(same.html).toContain("Vote sent");
    expect([same.button.isOff, next.button.isOff]).toEqual([true, true]);
    next.button.press();
    expect(vi.mocked(voteOnJoin).mock.calls).toEqual([["two", "priya", "approve"]]);
  });

  it("gives up after 30 s of good reads that don't show the vote; a failed one restarts", () => {
    const sent: VoteHold = {
      request: "priya",
      before: "true",
      list: [],
      phase: "sent",
      since: null,
    };
    const started = clockHold(sent, true, 1000);
    expect(clockHold(started, true, 1000 + GIVE_UP_MS - 1)).toBe(started);
    expect(clockHold(started, true, 1000 + GIVE_UP_MS).phase).toBe("unshown");
    expect(clockHold(started, false, 1000 + GIVE_UP_MS)).toMatchObject({
      phase: "sent",
      since: null,
    });
  });

  it.each<[boolean, string, string]>([
    [true, "Invite sent to Kim", "reached"],
    [false, "Kim wasn&#x27;t reached, so they have no invite", "Invite sent"],
  ])("says whether the invite arrived: %s", (delivered, said, unsaid) => {
    const html = renderToStaticMarkup(<InviteLine who="Kim" delivered={delivered} />);
    expect(html).toContain(said);
    expect(html).not.toContain(unsaid);
  });
});
