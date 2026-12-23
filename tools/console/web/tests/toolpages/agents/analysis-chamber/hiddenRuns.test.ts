// The hidden-run store: what loads from a damaged store, and the write rules.
import { afterEach, expect, it, vi } from "vitest";
import {
  loadHiddenRuns,
  MAX_HIDDEN,
  splitRuns,
  withHidden,
  withoutHidden,
} from "../../../../src/toolpages/agents/analysis-chamber/hide/hiddenRuns";

afterEach(() => vi.unstubAllGlobals());

const stubStore = (getItem: () => string | null) => vi.stubGlobal("localStorage", { getItem });

it.each([
  ["missing", () => null, []],
  ["not json", () => "not json", []],
  ["not a list", () => '{"a":1}', []],
  [
    "throws",
    () => {
      throw new Error("blocked");
    },
    [],
  ],
  ["mixed entries", () => '["run-1", 5, "../x", "Run-2", "run-2"]', ["run-1", "run-2"]],
])("loads %s", (_name, getItem, expected) => {
  stubStore(getItem);
  expect([...loadHiddenRuns()]).toEqual(expected);
});

it("keeps only ids of present runs, deduped and capped, and splits by hidden", () => {
  const runs = Array.from({ length: MAX_HIDDEN + 1 }, (_, i) => ({ runId: `run-${i}` }));
  const ids = runs.map((run) => run.runId);
  const next = withHidden(new Set(["run-gone", "run-0"]), ids, runs);
  expect(next).toHaveLength(MAX_HIDDEN);
  expect(next).not.toContain("run-gone");
  expect(next).not.toContain("run-0");
  expect(next.at(-1)).toBe(`run-${MAX_HIDDEN}`);
  expect(withoutHidden(new Set(["run-1", "run-2"]), "run-1", runs)).toEqual(["run-2"]);
  const split = splitRuns(runs.slice(0, 2), new Set(["run-1", "run-nowhere"]));
  expect(split.hidden).toEqual([{ runId: "run-1" }]);
  expect(split.shown).toEqual([{ runId: "run-0" }]);
});
