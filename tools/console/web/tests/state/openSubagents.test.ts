// The saved open subagent lists: what loads from damaged storage, and the write rules.
import { describe, expect, it } from "vitest";
import {
  loadOpenSubagents,
  MAX_OPEN_SUBAGENTS,
  setSubagentsOpen,
} from "../../src/state/prefs/openSubagents";

describe("loadOpenSubagents", () => {
  it.each([
    ["missing", () => null, []],
    ["not json", () => "{not json", []],
    ["not a list", () => '{"a":1}', []],
    [
      "throws",
      () => {
        throw new Error("blocked");
      },
      [],
    ],
    ["mixed entries", () => '["mgr-a", 5, "", null, "mgr-b"]', ["mgr-a", "mgr-b"]],
  ] as [string, () => string | null, string[]][])("loads %s", (_name, getItem, expected) => {
    expect(loadOpenSubagents({ getItem })).toEqual(expected);
    expect(loadOpenSubagents(null)).toEqual([]);
  });
});

describe("setSubagentsOpen", () => {
  it("opens and closes one agent at a time without losing another's choice, deduped and capped", () => {
    const map = new Map<string, string>();
    const storage = {
      getItem: (key: string) => map.get(key) ?? null,
      setItem: (key: string, value: string) => void map.set(key, value),
    };
    setSubagentsOpen("a", true, storage);
    setSubagentsOpen("b", true, storage);
    setSubagentsOpen("a", true, storage);
    expect(loadOpenSubagents(storage)).toEqual(["b", "a"]);
    setSubagentsOpen("b", false, storage);
    expect(loadOpenSubagents(storage)).toEqual(["a"]);

    for (let index = 0; index <= MAX_OPEN_SUBAGENTS; index += 1) {
      setSubagentsOpen(`id-${index}`, true, storage);
    }
    const kept = loadOpenSubagents(storage);
    expect(kept).toHaveLength(MAX_OPEN_SUBAGENTS);
    expect(kept).not.toContain("a");
    expect(kept).not.toContain("id-0");
    expect(kept.at(-1)).toBe(`id-${MAX_OPEN_SUBAGENTS}`);

    const refusing = {
      getItem: () => null,
      setItem: () => {
        throw new Error("full");
      },
    };
    expect(() => setSubagentsOpen("x", true, refusing)).not.toThrow();
  });
});
