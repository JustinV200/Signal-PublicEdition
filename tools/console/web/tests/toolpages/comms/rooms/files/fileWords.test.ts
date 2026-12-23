// What a file's row says about its sync.
import { describe, expect, it } from "vitest";
import type { RoomFile } from "../../../../../src/api/rooms";
import { fileState } from "../../../../../src/toolpages/comms/rooms/files/fileWords";

const NOW = Date.parse("2026-12-22T12:00:00Z");
const file = (over: Partial<RoomFile>) =>
  ({
    size: 100,
    state: "synced",
    done: null,
    syncedAt: "2026-12-22T11:58:00Z",
    ...over,
  }) as RoomFile;

describe("fileState", () => {
  it.each<[string, Partial<RoomFile>, string]>([
    ["synced", {}, "synced 2m ago"],
    ["half way", { state: "syncing", done: 40 }, "syncing 40%"],
    ["done, not placed", { state: "syncing", done: 100 }, "syncing 99%"],
    ["more than the size", { state: "syncing", done: 300 }, "syncing 99%"],
    ["no size", { state: "syncing", done: 0, size: 0 }, "syncing"],
    ["no progress", { state: "syncing" }, "syncing"],
    ["waiting", { state: "waiting", syncedAt: null }, "waiting for sync"],
  ])("%s", (_name, over, words) => {
    expect(fileState(file(over), NOW).words).toBe(words);
  });
});
