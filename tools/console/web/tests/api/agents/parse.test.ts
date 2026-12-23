// The tree's new fields from the daemon: activity, idle since, pinned and unread, each with a
// safe fallback when the daemon sends nothing usable.
import { describe, expect, it } from "vitest";
import { parseTree } from "../../../src/api/agents/parse";

const manager = (fields: Record<string, unknown>) => ({
  tree: { main: null, managers: [{ id: "m1", role: "manager", name: "Weekly plan", ...fields }] },
});

describe("parseTree", () => {
  it("reads activity, idle since, pinned and unread", () => {
    const [node] = parseTree(
      manager({ activity: "inactive", idle_since: "2026-12-20 09:12:00", pinned: true, unread: 3 }),
    ).managers;
    expect(node).toMatchObject({
      activity: "inactive",
      idleSince: "2026-12-20 09:12:00",
      pinned: true,
      unread: 3,
    });
  });

  it.each([
    ["missing", {}],
    ["odd values", { activity: "busy", idle_since: 5, pinned: "yes", unread: -2 }],
    ["a fraction", { unread: 1.5 }],
  ])("falls back for %s", (_name, fields) => {
    const [node] = parseTree(manager(fields)).managers;
    expect(node).toMatchObject({ activity: null, idleSince: null, pinned: false, unread: 0 });
  });
});
