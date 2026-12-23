// The agent thread's overlap and conflict lines: no false count, and "couldn't check" is never
// shown as "no warnings".
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { CodeWarning, RoomHead } from "../../../../src/api/rooms";
import { CodeWarnings } from "../../../../src/toolpages/comms/rooms/agent/CodeWarnings";

const reads = vi.hoisted(() => ({ part: {} }));

vi.mock("../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomPart: () => reads.part,
}));

const sam = { key: "s", name: "Sam", keyShort: "5B0D E4A8", keyFull: "" };
const warning = (over: Partial<CodeWarning>): CodeWarning => ({
  kind: "overlap",
  repo: "one",
  branch: "main",
  who: sam,
  paths: ["a.py"],
  text: "",
  morePaths: false,
  ...over,
});

function draw(warnings: CodeWarning[], unchecked: string[] = []) {
  reads.part = {
    data: { warnings, unchecked, repos: [{ id: "one", name: "Signal" }] },
    error: null,
  };
  const room = { id: "r", mode: "full_trust" } as RoomHead;
  return renderToStaticMarkup(<CodeWarnings room={room} />)
    .replace(/<[^>]*>/g, "")
    .replaceAll("&#x27;", "'");
}

const UNCHECKED = "Couldn't check for overlaps and conflicts.";

describe("CodeWarnings", () => {
  it.each<[string, Partial<CodeWarning>, string]>([
    ["an overlap", {}, "Overlap with 5B0D E4A8Samboth touch a.py in Signal (main)"],
    ["a conflict", { kind: "conflict" }, "Conflict with 5B0D E4A8Samboth change a.py in"],
    ["main", { kind: "conflict", who: null }, "Conflict with maina.py in Signal"],
    [
      "someone gone",
      { who: { ...sam, key: "unknown" } },
      "Overlap with someone who can't be looked up any more",
    ],
    ["many paths", { paths: ["a", "b", "c", "d", "e"] }, "a, b, c and 2 more"],
    ["a cut list", { paths: ["a", "b", "c", "d"], morePaths: true }, "a, b, c and more"],
    ["no paths", { paths: [] }, "both changed the same files"],
  ])("words %s", (_name, over, line) => {
    expect(draw([warning(over)])).toContain(line);
  });

  it("keeps the rows and says when they couldn't all be checked, and nothing when none", () => {
    expect(draw([])).toBe("");
    expect(draw([], ["warnings"])).toContain(UNCHECKED);
    const some = draw([warning({})], ["warnings"]);
    expect(some).toContain("Overlap with");
    expect(some).toContain(UNCHECKED);
    expect(draw([1, 2, 3, 4, 5].map(() => warning({})))).toContain("2 more in Code");
  });
});
