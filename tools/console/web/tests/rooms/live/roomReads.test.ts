// The shared room store: reads are batched and never overlap, data survives a failure, live
// events patch or re-read, and a 401 stops it.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RequestError, UnauthorizedError } from "../../../src/api/client";
import type { RoomChangedPart, RoomDetail, RoomEvent } from "../../../src/api/rooms";
import { partsFor } from "../../../src/rooms/live/eventRules";
import { createRoomReads } from "../../../src/rooms/live/roomReads";
import type { RoomReadsDeps } from "../../../src/rooms/live/roomReads";
import { DETAIL } from "./detail";

function setup() {
  let emit: (event: RoomEvent) => void = () => {};
  let resync = () => {};
  const getRoom = vi.fn<RoomReadsDeps["getRoom"]>(async () => DETAIL);
  const reads = createRoomReads({
    getRoom,
    onEvent: (listener) => ((emit = listener), () => {}),
    onResync: (listener) => ((resync = listener), () => {}),
  });
  const changed = (parts: RoomChangedPart[]) =>
    emit({ type: "room.changed", data: { id: "e", room: "r", parts } });
  return {
    reads,
    getRoom,
    changed,
    emit: (event: RoomEvent) => emit(event),
    resync: () => resync(),
  };
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("a change to the list", () => {
  const listChanged: RoomEvent = {
    type: "room.changed",
    data: { id: "e", room: null, parts: ["list"] },
  };
  const gone = new RequestError("no such room", { code: "no_room" });

  it.each([
    ["that vanished says so", false],
    ["that came back loses the gone words", true],
  ])("re-reads an open room: one %s", async (_, isBack) => {
    const { reads, getRoom, emit } = setup();
    const answer = getRoom.getMockImplementation()!;
    if (isBack) getRoom.mockRejectedValueOnce(gone);
    reads.subscribe("r", null, () => {});
    await vi.advanceTimersByTimeAsync(0);
    getRoom.mockImplementation(isBack ? answer : () => Promise.reject(gone));
    emit(listChanged);
    await vi.advanceTimersByTimeAsync(250);
    expect(reads.snapshot("r").head.error?.code ?? null).toBe(isBack ? null : "no_room");
  });

  it("re-reads a part that still holds a failure", async () => {
    const { reads, getRoom, emit } = setup();
    const answer = getRoom.getMockImplementation()!;
    reads.subscribe("r", null, () => {});
    reads.subscribe("r", "files", () => {});
    await vi.advanceTimersByTimeAsync(0);
    getRoom.mockRejectedValue(new RequestError("daemon down", null));
    reads.refresh("r");
    await vi.advanceTimersByTimeAsync(0);
    expect(reads.snapshot("r").parts.files?.error).not.toBeNull();
    getRoom.mockImplementation(answer);
    emit(listChanged);
    await vi.advanceTimersByTimeAsync(250);
    expect(reads.snapshot("r").parts.files?.error).toBeNull();
  });

  it("re-reads a part whose read was still failing when the event came", async () => {
    const { reads, getRoom, emit } = setup();
    const answer = getRoom.getMockImplementation()!;
    let fail = () => {};
    getRoom.mockImplementationOnce(
      () => new Promise((_, reject) => (fail = () => reject(new Error("down")))),
    );
    reads.subscribe("r", "files", () => {});
    await vi.advanceTimersByTimeAsync(0);
    getRoom.mockImplementation(answer);
    emit(listChanged);
    await vi.advanceTimersByTimeAsync(250);
    fail();
    await vi.advanceTimersByTimeAsync(0);
    expect(reads.snapshot("r").parts.files?.error).toBeNull();
  });

  // Who pays and the thread fill are only in this part, so the bridge's word must re-read it.
  it("re-reads the agent panel's part when an event names it", async () => {
    const { reads, getRoom, changed } = setup();
    reads.subscribe("r", "agent", () => {});
    await vi.advanceTimersByTimeAsync(0);
    getRoom.mockClear();
    changed(["agent"]);
    await vi.advanceTimersByTimeAsync(250);
    expect(getRoom).toHaveBeenCalledExactlyOnceWith("r", ["agent"]);
  });

  it("takes a failed part along when an event names only other parts", async () => {
    const { reads, getRoom, changed } = setup();
    reads.subscribe("r", null, () => {});
    reads.subscribe("r", "files", () => {});
    await vi.advanceTimersByTimeAsync(0);
    getRoom.mockRejectedValueOnce(new Error("down"));
    reads.refresh("r");
    await vi.advanceTimersByTimeAsync(0);
    changed(["head"]);
    await vi.advanceTimersByTimeAsync(250);
    expect(reads.snapshot("r").parts.files?.error).toBeNull();
  });

  it("keeps what the first subscriber sees when a second one comes", async () => {
    const { reads, getRoom } = setup();
    getRoom.mockRejectedValue(gone);
    reads.subscribe("r", null, () => {});
    await vi.advanceTimersByTimeAsync(0);
    reads.subscribe("r", null, () => {});
    expect(reads.snapshot("r").head.error?.code).toBe("no_room");
  });

  it("forgets an old gone answer whole when the room is opened again", async () => {
    const { reads, getRoom, emit } = setup();
    const leave = reads.subscribe("r", null, () => {});
    await vi.advanceTimersByTimeAsync(0);
    getRoom.mockRejectedValue(gone);
    emit(listChanged);
    await vi.advanceTimersByTimeAsync(250);
    leave();
    reads.subscribe("r", null, () => {});
    expect(reads.snapshot("r").head).toEqual({ data: null, error: null });
  });
});

describe("room reads", () => {
  it("asks two parts of one tick in one read, and one more for events during a read", async () => {
    const { reads, getRoom, changed } = setup();
    let finish: (detail: RoomDetail) => void = () => {};
    getRoom.mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)));
    reads.subscribe("r", "members", () => {});
    reads.subscribe("r", "files", () => {});
    await vi.advanceTimersByTimeAsync(0);
    expect(getRoom).toHaveBeenCalledTimes(1);
    expect(getRoom).toHaveBeenLastCalledWith("r", ["members", "files"]);

    changed(["files"]);
    changed(["files", "head"]);
    await vi.advanceTimersByTimeAsync(1000);
    expect(getRoom).toHaveBeenCalledTimes(1);
    finish(DETAIL);
    await vi.advanceTimersByTimeAsync(0);
    expect(getRoom).toHaveBeenCalledTimes(2);
    expect(getRoom).toHaveBeenLastCalledWith("r", ["files"]);
  });

  it("keeps the data when a later read fails", async () => {
    const { reads, getRoom, changed } = setup();
    reads.subscribe("r", "members", () => {});
    await vi.advanceTimersByTimeAsync(0);
    getRoom.mockRejectedValueOnce(new Error("down"));
    changed(["members"]);
    await vi.advanceTimersByTimeAsync(200);
    const { head, parts } = reads.snapshot("r");
    expect(head.data?.id).toBe("r");
    expect(head.error?.error).toBe("down");
    expect(parts.members?.data?.members).toHaveLength(1);
    expect(parts.members?.error?.error).toBe("down");
  });

  it("keeps what arrives by event during a read over that read's reply", async () => {
    const { reads, getRoom, emit } = setup();
    let finish: (detail: RoomDetail) => void = () => {};
    reads.subscribe("r", "agent", () => {});
    reads.subscribe("r", "members", () => {});
    await vi.advanceTimersByTimeAsync(0);
    getRoom.mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)));
    reads.refresh("r");
    await vi.advanceTimersByTimeAsync(0);
    const members = [{ key: "k", online: true, lastSeen: null }];
    emit({ type: "room.presence", data: { id: "e", room: "r", members } });
    emit({ type: "room.working", data: { id: "e", room: "r", asks: [] } });
    finish(DETAIL);
    await vi.advanceTimersByTimeAsync(0);
    expect(reads.snapshot("r").head.data?.online).toBe(1);
    expect(reads.snapshot("r").parts.members?.data?.members[0].online).toBe(true);
    expect(reads.snapshot("r").working).toEqual([]);
  });

  it.each([
    ["resync", "between reads"],
    ["reopen", "between reads"],
    ["resync", "mid-read"],
    ["reopen", "mid-read"],
  ])("drops a working ask that may have ended: %s, %s", async (how, when) => {
    const { reads, getRoom, resync } = setup();
    const close = reads.subscribe("r", "agent", () => {});
    await vi.advanceTimersByTimeAsync(0);
    expect(reads.snapshot("r").working).toEqual([{ ask: "read" }]);
    let finish = () => {};
    if (when === "mid-read") {
      getRoom.mockImplementationOnce(
        () => new Promise((resolve) => (finish = () => resolve(DETAIL))),
      );
      reads.refresh("r");
      await vi.advanceTimersByTimeAsync(0);
    }
    // The read after this fails, so only what was cleared keeps the ask away.
    getRoom.mockRejectedValueOnce(new Error("down"));
    if (how === "resync") resync();
    else {
      close();
      reads.subscribe("r", "agent", () => {});
    }
    expect(reads.snapshot("r").working).toEqual([]);
    finish();
    await vi.advanceTimersByTimeAsync(0);
    expect(getRoom).toHaveBeenLastCalledWith("r", ["agent"]);
    expect(reads.snapshot("r").working).toEqual([]);
  });

  it("patches presence into the head and members with no read", async () => {
    const { reads, getRoom, emit } = setup();
    reads.subscribe("r", "members", () => {});
    await vi.advanceTimersByTimeAsync(0);
    const members = [{ key: "k", online: true, lastSeen: "2026-12-21T10:00:00Z" }];
    emit({ type: "room.presence", data: { id: "e", room: "r", members } });
    await vi.advanceTimersByTimeAsync(1000);
    expect(getRoom).toHaveBeenCalledTimes(1);
    expect(reads.snapshot("r").head.data?.online).toBe(1);
    expect(reads.snapshot("r").parts.members?.data?.members[0]).toMatchObject(members[0]);
  });

  it.each([
    [["head"], ["head"]],
    [["members"], ["members", "history", "reports"]],
    [["list", "thread"], []],
    [["code", "code"], ["code"]],
  ] as [RoomChangedPart[], string[]][])("partsFor(%j)", (parts, names) => {
    expect(partsFor(parts)).toEqual(names);
  });

  // `null`: a subscriber that outlived the sign-out, asking for what is already subscribed.
  it.each([null, "files" as const])("reads again after a 401 once %s subscribes", async (part) => {
    const { reads, getRoom, changed } = setup();
    getRoom.mockRejectedValueOnce(new UnauthorizedError());
    reads.subscribe("r", null, () => {});
    await vi.advanceTimersByTimeAsync(0);
    expect(reads.snapshot("r").isSignedOut).toBe(true);
    changed(["head"]);
    await vi.advanceTimersByTimeAsync(1000);
    expect(getRoom).toHaveBeenCalledTimes(1);
    reads.subscribe("r", part, () => {});
    await vi.advanceTimersByTimeAsync(0);
    expect(getRoom).toHaveBeenCalledTimes(2);
  });

  it("reads a part the 401 left unread along with whatever reads next", async () => {
    const { reads, getRoom } = setup();
    getRoom.mockRejectedValueOnce(new UnauthorizedError());
    reads.subscribe("r", "members", () => {});
    await vi.advanceTimersByTimeAsync(0);
    reads.subscribe("r", "files", () => {});
    await vi.advanceTimersByTimeAsync(0);
    expect(getRoom).toHaveBeenLastCalledWith("r", expect.arrayContaining(["members", "files"]));
  });
});
