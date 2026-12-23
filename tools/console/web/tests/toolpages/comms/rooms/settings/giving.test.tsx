// Full auto and file sharing send nothing that gives until the question is answered yes, and
// what couldn't be read draws no value while its off button stays.
import type { ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FullAuto } from "../../../../../src/toolpages/comms/rooms/settings/access/FullAuto";
import { RunsAsks } from "../../../../../src/toolpages/comms/rooms/settings/access";
import { AgentSharing } from "../../../../../src/toolpages/comms/rooms/settings/share/AgentSharing";

const page = vi.hoisted(() => ({
  cells: [] as unknown[],
  next: 0,
  flip: (() => {}) as (on: boolean) => void,
  yes: null as null | (() => void),
  offers: [] as string[],
  setAccess: vi.fn(),
  setShare: vi.fn(),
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
vi.mock("../../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  setAccess: page.setAccess,
  setShareSetting: page.setShare,
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  refreshRoom: () => {},
  useRoomAction: () => ({ isPending: false, run: async (call: () => unknown) => call() }),
  ActionLine: () => null,
}));
vi.mock("../../../../../src/ui", async (original) => ({
  ...(await original<object>()),
  Switch: (props: { onChange(on: boolean): void }) => {
    page.flip = props.onChange;
    return null;
  },
}));
vi.mock("../../../../../src/toolpages/comms/rooms/settings/form", async (original) => ({
  ...(await original<object>()),
  AskFirst: (props: { onYes(): void }) => {
    page.yes = props.onYes;
    return null;
  },
  TakeBack: (props: { label: string; isOffered: boolean }) => {
    if (props.isOffered) page.offers.push(props.label);
    return null;
  },
}));

function draw(element: React.ReactElement): string {
  page.next = 0;
  page.yes = null;
  page.offers = [];
  return renderToStaticMarkup(element);
}

type Props = ComponentProps<typeof AgentSharing>;
const section = (data: object | null, error: object | null = null) => {
  const room = { id: "r", mode: "full_trust", yourMode: "full_trust" };
  return { room, settings: { data, error }, blockedWhy: null } as unknown as Props;
};

beforeEach(() => {
  page.cells = [];
  vi.clearAllMocks();
});

describe("giving", () => {
  it("turns full auto on only after yes, and off at once", () => {
    draw(<FullAuto room="r" isOn={false} blockedWhy={null} />);
    page.flip(true);
    expect(page.setAccess).not.toHaveBeenCalled();
    draw(<FullAuto room="r" isOn={false} blockedWhy={null} />);
    page.yes?.();
    expect(page.setAccess).toHaveBeenCalledWith("r", { fullAuto: true });
    draw(<FullAuto room="r" isOn blockedWhy={null} />);
    page.flip(false);
    expect(page.setAccess).toHaveBeenLastCalledWith("r", { fullAuto: false });
  });

  it("asks before sharing goes from off to ask", () => {
    const props = section({ fileSharing: "off", unchecked: [] });
    const html = draw(<AgentSharing {...props} />);
    expect(html).toContain("Agents may share files");
    expect(page.yes).toBeNull();
    expect(page.setShare).not.toHaveBeenCalled();
  });

  it("draws no value from a failed read, and still offers off", () => {
    const failed = section(null, { code: "", error: "no" });
    expect(draw(<AgentSharing {...failed} />)).not.toContain("radio");
    expect(page.offers).toEqual(["Turn file sharing off"]);
  });

  it("offers Don't run them when whether you chose isn't known", () => {
    const access = { toolPicks: [], fullAuto: false, contribute: null, contributing: null };
    draw(<RunsAsks {...section({ access, unchecked: [] })} />);
    expect(page.offers).toEqual(["Don't run them"]);
  });
});
