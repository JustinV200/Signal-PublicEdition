// The runs list with a saved hidden run: it is left out, counted, and nothing is posted.
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, expect, it, vi } from "vitest";
import type { ListState } from "../../../../src/toolpages/frame";
import { RunsView } from "../../../../src/toolpages/agents/analysis-chamber/RunsView";

afterEach(() => vi.unstubAllGlobals());

const run = (run_id: string, question: string, status: string) => ({
  run_id,
  question,
  phase: "collect",
  status,
  percent: 30,
  personal: false,
});

it("leaves a saved hidden run out, counts it and never calls fetch", () => {
  const fetchSpy = vi.fn();
  vi.stubGlobal("fetch", fetchSpy);
  vi.stubGlobal("localStorage", { getItem: () => '["run-2"]', setItem: () => {} });
  const state = { tool: "analysis-chamber", refresh: () => {}, askMain: () => {} };
  const data = {
    runs: [run("run-1", "First question", "done"), run("run-2", "Second question", "failed")],
  };
  const html = renderToStaticMarkup(<RunsView data={data} state={state as unknown as ListState} />);
  expect(html).toContain("First question");
  expect(html).not.toContain("Second question");
  expect(html).toContain("Show hidden (1)");
  expect(html).toContain("1 hidden");
  expect(html).toContain("never deleted");
  expect(html).not.toContain("Hide all failed");
  expect(fetchSpy).not.toHaveBeenCalled();
});
