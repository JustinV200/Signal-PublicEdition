// Raising a notification, with a fake Notification: never a real one.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RoomNotice } from "../../../../../src/api/rooms";
import { raise } from "../../../../../src/toolpages/comms/rooms/notify/raise";

const notice: RoomNotice = {
  id: "1",
  room: "r1",
  roomName: "Website project",
  kind: "message",
  who: "Sam",
  whoKey: "7F3A 91C2",
  thread: "agent",
  at: "",
  text: "hi",
  paths: [],
  morePaths: false,
  withMain: null,
  isMe: false,
};

function fake(permission: NotificationPermission) {
  const made: Shown[] = [];
  class Shown {
    static permission = permission;
    onclick: (() => void) | null = null;
    close = vi.fn();
    constructor(
      readonly title: string,
      readonly options: NotificationOptions,
    ) {
      made.push(this);
    }
  }
  return { Notify: Shown as unknown as typeof Notification, made };
}

describe("raise", () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each([
    ["without permission", "default", null],
    ["when blocked", "denied", null],
    ["for the room on screen", "granted", "r1"],
  ] as const)("shows nothing %s", (_, permission, onScreen) => {
    const { Notify, made } = fake(permission);
    raise(notice, { Notify, isOnScreen: (room) => room === onScreen, open: vi.fn() });
    expect(made).toEqual([]);
  });

  it("shows another room's, and a click only opens that room and thread", () => {
    const focus = vi.fn();
    const fetch = vi.fn();
    vi.stubGlobal("window", { focus });
    vi.stubGlobal("fetch", fetch);
    const open = vi.fn();
    const { Notify, made } = fake("granted");

    raise(notice, { Notify, isOnScreen: (room) => room === "r2", open });

    expect(made).toHaveLength(1);
    expect(made[0].options).toMatchObject({ tag: "rooms:r1:message", silent: true });
    expect(made[0].options).not.toHaveProperty("actions");
    expect(open).not.toHaveBeenCalled();
    made[0].onclick?.();
    expect(focus).toHaveBeenCalled();
    expect(open.mock.calls).toEqual([["r1", "agent"]]);
    expect(made[0].close).toHaveBeenCalled();
    expect(fetch).not.toHaveBeenCalled();
  });
});
