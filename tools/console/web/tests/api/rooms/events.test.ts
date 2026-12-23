// Each `room.*` event parses, a malformed one is null, and the bus survives a throwing listener.
import { describe, expect, it, vi } from "vitest";
import { parseRoomEvent, publishRoomEvent, subscribeRoomEvents } from "../../../src/api/rooms";
import type { RoomEvent } from "../../../src/api/rooms";
import { parseServerEvent } from "../../../src/api/parse";
import { hex, thread } from "./examples";

const base = { id: "4c", room: hex("7f3a") };

const EVENTS: [string, object][] = [
  ["room.chat", { message: thread.messages[0] }],
  ["room.agent", { message: thread.messages[1] }],
  ["room.typing", { people: [{ key: hex("5b0d"), name: "Sam Reyes", keyShort: "", keyFull: "" }] }],
  ["room.receipt", { thread: "chat", seen: thread.seen }],
  ["room.presence", { members: [{ key: hex("5b0d"), online: true, lastSeen: null }] }],
  ["room.working", { asks: [] }],
  ["room.changed", { parts: ["head", "members"] }],
  ["room.unread", { unread: { chat: 1, agent: 0, mentions: 0, events: 0 } }],
  [
    "room.notice",
    { roomName: "Website project", kind: "kick", who: null, at: "", text: "", paths: [] },
  ],
];
// Every notice carries these too.
const NOTICE_FLAGS = {
  morePaths: false,
  withMain: null,
  isMe: true,
  whoKey: "7F3A 91C2",
  thread: "agent",
};

describe("room events", () => {
  it.each(EVENTS)("parses %s and refuses a malformed one", (name, extra) => {
    const data = { ...base, ...extra, ...(name === "room.notice" ? NOTICE_FLAGS : {}) };
    expect(parseServerEvent(name, JSON.stringify(data))).toEqual({ type: name, data });
    expect(parseRoomEvent(name, base)).toBeNull();
    expect(parseRoomEvent(name, { ...data, id: undefined })).toBeNull();
  });

  it.each([
    [{ morePaths: false, withMain: true }, false, true],
    [{ morePaths: true, withMain: false }, true, false],
    [{}, true, null],
    [{ morePaths: "no", withMain: "yes" }, true, null],
  ])("reads the notice flags %j", (flags, morePaths, withMain) => {
    const data = { ...base, kind: "conflict", ...flags };
    expect(parseRoomEvent("room.notice", data)?.data).toMatchObject({ morePaths, withMain });
  });

  it("lets changed name no room, but no other event, and knows no other name", () => {
    const list = { id: "a", room: null, parts: ["list"] };
    expect(parseRoomEvent("room.changed", list)).toEqual({ type: "room.changed", data: list });
    expect(parseRoomEvent("room.typing", { ...list, people: [] })).toBeNull();
    expect(parseRoomEvent("room.secret", base)).toBeNull();
    expect(parseRoomEvent("room.receipt", { ...base, seen: [] })).toBeNull();
  });

  it("goes on to the next listener when one throws", () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    const heard: RoomEvent[] = [];
    const stopBad = subscribeRoomEvents(() => {
      throw new Error("boom");
    });
    const stopGood = subscribeRoomEvents((event) => heard.push(event));
    publishRoomEvent({ type: "room.typing", data: { ...base, people: [] } });
    stopBad();
    stopGood();
    publishRoomEvent({ type: "room.typing", data: { ...base, people: [] } });
    expect(heard).toHaveLength(1);
    log.mockRestore();
  });
});
