// The typed file list survives a read that fails and comes back: the rows go, the text doesn't.
import type { ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { JoinReport } from "../../../../../src/toolpages/comms/rooms/settings/share/JoinReport";

interface Box {
  typed: string;
  isChanging: boolean;
}

const page = vi.hoisted(() => ({
  cells: [] as unknown[],
  next: 0,
  box: null as Box | null,
  setBox: (() => {}) as (box: Box) => void,
}));

// State is kept between draws, one cell per useState call, as a mounted component keeps it.
vi.mock("react", async (original) => {
  const real = await original<Record<string, unknown>>();
  const useState = (first: unknown) => {
    const at = page.next++;
    if (at >= page.cells.length) page.cells.push(first);
    return [page.cells[at], (value: unknown) => (page.cells[at] = value)];
  };
  return { ...real, useState };
});
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomAction: () => ({ isPending: false, outcome: null }),
  ActionLine: () => null,
}));
vi.mock("../../../../../src/toolpages/comms/rooms/settings/form", async (original) => ({
  ...(await original<object>()),
  TakeBack: () => null,
}));
vi.mock("../../../../../src/toolpages/comms/rooms/settings/share/ReportRow", () => ({
  dropTicks: () => {},
  ReportRow: (props: { box: Box; setBox(box: Box): void }) => {
    page.box = props.box;
    page.setBox = props.setBox;
    return null;
  },
}));

function draw(isRead: boolean) {
  const data = isRead ? { optIn: { ticked: [] }, unchecked: [] } : null;
  const settings = { data, error: isRead ? null : { code: "", error: "no" } };
  const props = { room: { id: "r" }, settings, blockedWhy: null } as unknown;
  page.next = 0;
  page.box = null;
  renderToStaticMarkup(<JoinReport {...(props as ComponentProps<typeof JoinReport>)} />);
}

describe("JoinReport", () => {
  it("keeps the typed paths over a failed read", () => {
    const typed = { typed: "C:\\one.txt\nC:\\two.txt", isChanging: true };
    draw(true);
    page.setBox(typed);
    draw(false);
    expect(page.box).toBeNull();
    draw(true);
    expect(page.box).toEqual(typed);
  });
});
