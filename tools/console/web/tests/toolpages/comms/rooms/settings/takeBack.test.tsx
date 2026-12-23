// A take-back's "done" line can't outlive what it said.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { TakeBack } from "../../../../../src/toolpages/comms/rooms/settings/form";

const page = vi.hoisted(() => ({ cells: [] as unknown[], next: 0, clear: vi.fn() }));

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
  useRoomAction: () => ({ isPending: false, outcome: null, clear: page.clear }),
  ActionLine: () => null,
}));

function draw(isOffered: boolean) {
  page.next = 0;
  renderToStaticMarkup(
    <TakeBack
      label="Turn off"
      done="It is off"
      run={() => new Promise<never>(() => {})}
      onSettled={() => {}}
      isOffered={isOffered}
    />,
  );
}

describe("TakeBack", () => {
  it("drops its done line once the thing is on again, and not before", () => {
    draw(true);
    draw(false);
    expect(page.clear).not.toHaveBeenCalled();
    draw(true);
    draw(true);
    expect(page.clear).toHaveBeenCalledTimes(1);
  });
});
