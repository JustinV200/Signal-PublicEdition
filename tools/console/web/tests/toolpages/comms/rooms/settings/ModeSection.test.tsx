// The mode: a member sees why it can't be changed, and a mode picked before someone else changed
// it can't be saved over theirs without choosing again.
import type { ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomMode } from "../../../../../src/api/rooms";
import { ModeSection } from "../../../../../src/toolpages/comms/rooms/settings/mode";

const page = vi.hoisted(() => ({ pick: (() => {}) as (mode: string) => void }));

vi.mock("../../../../../src/toolpages/comms/rooms/shared", () => ({
  ModeChoices: (props: { onChange(mode: string): void; offReason?: string }) => {
    page.pick = props.onChange;
    return <p>{props.offReason}</p>;
  },
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomPart: () => ({ data: null, error: { error: "no", code: "" } }),
  useRoomAction: () => ({ isPending: false, outcome: null, lineRef: { current: null } }),
}));

function draw(id: string, mode: RoomMode, isOwner: boolean): string {
  const room = { id, you: { canAct: { mode: isOwner } } };
  const settings = { data: { mode, unchecked: [] }, error: null };
  const props = { room, settings, blockedWhy: null, ownerBlockedWhy: null } as unknown;
  return renderToStaticMarkup(<ModeSection {...(props as ComponentProps<typeof ModeSection>)} />);
}

describe("ModeSection", () => {
  it("tells a member why, and that opt-ins couldn't be read", () => {
    const html = draw("a", "secure", false);
    expect(html).toContain("Only the owner changes the mode");
    expect(html).toContain("Couldn&#x27;t read who has opted in");
  });

  it("asks again when the mode changed under a picked one", () => {
    draw("b", "secure", true);
    page.pick("full_trust");
    expect(draw("b", "secure", true)).toContain("Each member moves up only when they opt in");
    const html = draw("b", "chat_only", true);
    expect(html).toContain("This changed while you were editing. It is now Chat only.");
    expect(html).toMatch(/aria-description="choose one first"/);
  });
});
