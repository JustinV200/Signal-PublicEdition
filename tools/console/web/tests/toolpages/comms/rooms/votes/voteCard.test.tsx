// The join request card: who voted, which request a click votes on, and untrusted names.
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { JoinRequest, Person, RoomHead } from "../../../../../src/api/rooms";
import { voteOnJoin } from "../../../../../src/api/rooms";
import { RequestCard } from "../../../../../src/toolpages/comms/rooms/votes";
import { voteWords } from "../../../../../src/toolpages/comms/rooms/votes/voteWords";

const clicks = vi.hoisted(() => new Map<string, () => void>());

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
// Buttons record what a click would do.
vi.mock("../../../../../src/ui", async (original) => ({
  ...(await original<object>()),
  Button: (props: { children: unknown; onClick(): void }) => {
    const label = [props.children].flat().join("");
    clicks.set(label, props.onClick);
    return <button type="button">{label}</button>;
  },
}));

const person = (key: string, name: string | null): Person => ({
  key,
  keyShort: `K-${key}`,
  keyFull: key,
  name,
  role: "member",
  label: null,
  labelText: "",
});
const you = person("you", "Ali");
const sam = person("sam", "Sam");

const request = (over: Partial<JoinRequest> = {}): JoinRequest => ({
  id: "r1",
  joiner: person("p1", "Priya"),
  via: "code",
  at: null,
  codePublic: null,
  inviter: null,
  approved: [],
  waitingOn: [you, sam],
  youCanVote: true,
  youCanOverride: false,
  ...over,
});

const render = (over: Partial<JoinRequest> = {}, roomId = "room") =>
  renderToStaticMarkup(
    <RequestCard
      room={{ id: roomId, you: { key: "you" } } as unknown as RoomHead}
      request={request(over)}
      now={0}
      blockedWhy={null}
      refreshList={() => {}}
    />,
  );

beforeEach(() => clicks.clear());

describe("vote card", () => {
  it("says who voted, with keys before names and only the read offline", () => {
    const words = voteWords({ approved: [sam, you], waitingOn: [person("jo", "Jo")] }, "you", [
      { key: "jo", online: false },
    ]);
    expect(words).toEqual({
      approved: "K-sam ⁨Sam⁩, you",
      notVoted: "K-jo ⁨Jo⁩ (offline)",
      tally: "2 of 3",
    });
    expect(voteWords({ approved: [], waitingOn: [sam] }, "you", null).notVoted).not.toContain(
      "offline",
    );
  });

  it("votes on the card's own request with the button's own choice", () => {
    // Two rooms: one room takes no second vote until it has been read again.
    render({ id: "r2" }, "a");
    clicks.get("Deny")?.();
    render({ id: "r3" }, "b");
    clicks.get("Approve")?.();
    expect(vi.mocked(voteOnJoin).mock.calls).toEqual([
      ["a", "r2", "deny"],
      ["b", "r3", "approve"],
    ]);
  });

  it("offers override only with the right, and no vote once yours is in", () => {
    expect(render()).not.toContain("Override");
    expect(render({ youCanOverride: true })).toContain("Override for K-sam");
    const after = render({ approved: [you], waitingOn: [sam], youCanVote: false });
    expect(after).toContain("You approved · waiting for K-sam");
    expect(after).not.toContain(">Approve<");
  });

  it("keeps a hostile name text", () => {
    const html = render({ joiner: person("x", '<img src=x onerror="1">◆ Approved') });
    expect(html).not.toContain("<img");
    expect(html).not.toContain("◆");
  });
});
