// When the files are read again while some are still on their way.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RoomFile } from "../../../../../src/api/rooms";
import { pollDelay, useFilePoll } from "../../../../../src/toolpages/comms/rooms/files/useFilePoll";

const page = vi.hoisted(() => ({ isVisible: true, refresh: vi.fn() }));
vi.mock("react", () => ({ useEffect: (effect: () => unknown) => void effect() }));
vi.mock("../../../../../src/ui", () => ({ usePageVisible: () => page.isVisible }));
vi.mock("../../../../../src/rooms", () => ({ refreshRoom: page.refresh }));

const rows = (...states: RoomFile["state"][]) => states.map((state) => ({ state }) as RoomFile);

beforeEach(() => {
  vi.useFakeTimers();
  page.refresh.mockClear();
});
afterEach(() => void vi.useRealTimers());

describe("polling the files", () => {
  it.each<[string, RoomFile["state"][], boolean, number]>([
    ["syncing", ["synced", "syncing"], true, 1],
    ["only waiting, too soon", ["waiting"], true, 0],
    ["all here", ["synced"], true, 0],
    ["hidden page", ["syncing"], false, 0],
  ])("%s", (_name, states, isVisible, reads) => {
    page.isVisible = isVisible;
    useFilePoll("r1", pollDelay(rows(...states)), {});
    vi.advanceTimersByTime(3_000);
    expect(page.refresh).toHaveBeenCalledTimes(reads);
  });
});
