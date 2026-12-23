// The `schedules` event: a valid one parses, and a bad tool id or a missing id is refused (the
// stream logs and drops it), so a hostile or stale server can't make a page re-read by name.
import { describe, expect, it } from "vitest";
import { parseServerEvent } from "../../src/api/parse";
import { initialState, reduce } from "../../src/state/reducer";

const parse = (data: unknown) => parseServerEvent("schedules", JSON.stringify(data));

describe("the schedules event", () => {
  it("parses a good one and counts it in the store", () => {
    const event = parse({ id: "e1", tool: "mail-digest", at: "2026-12-20T12:00:00.000Z" });
    expect(event).toEqual({ type: "schedules", data: { id: "e1", tool: "mail-digest" } });

    const once = reduce(initialState, { type: "server", event: event!, now: 1 });
    const twice = reduce(once, { type: "server", event: event!, now: 2 });
    expect(twice.schedulesChanged).toEqual({ tool: "mail-digest", seq: 2 });
  });

  it.each([
    { id: "e1", tool: "Bad Tool" },
    { id: "e1", tool: "" },
    { id: "e1" },
    { tool: "sleepmode" },
  ])("refuses %j", (data) => {
    expect(() => parse(data)).toThrow();
  });
});
