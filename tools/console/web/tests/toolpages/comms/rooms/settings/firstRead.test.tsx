// The share section draws from its first, empty read on: no row before there is something to
// show, then all three with their parts.
import type { ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ShareSection } from "../../../../../src/toolpages/comms/rooms/settings/share";

vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomAction: () => ({ isPending: false, outcome: null }),
  ActionLine: () => null,
}));

const empty = {
  ticked: [],
  information: null,
  files: [],
  scripts: [],
  tooBig: false,
  collecting: true,
};

function draw(data: object | null): string {
  const room = { id: "r", mode: "full_trust", yourMode: "full_trust" };
  const props = { room, settings: { data, error: null }, blockedWhy: null } as unknown;
  return renderToStaticMarkup(<ShareSection {...(props as ComponentProps<typeof ShareSection>)} />);
}

describe("ShareSection", () => {
  it("draws from the first empty read on", () => {
    expect(draw(null)).not.toContain("checkbox");
    const html = draw({ optIn: empty, fileSharing: "ask", unchecked: [] });
    expect(html.match(/type="checkbox"/g)).toHaveLength(3);
  });
});
