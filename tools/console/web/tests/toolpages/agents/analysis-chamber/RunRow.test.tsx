// A run's text comes from the chamber, so it renders as text: a question that is markup
// shows as characters, never as an element.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import type { ListState } from "../../../../src/toolpages/frame";
import type { Run } from "../../../../src/toolpages/agents/analysis-chamber/parse";
import { RunRow } from "../../../../src/toolpages/agents/analysis-chamber/RunRow";

const RUN: Run = {
  runId: "run-1",
  question: "<img src=x onerror=alert(1)>",
  phase: "collect",
  status: "failed",
  percent: 30,
  queuePosition: null,
  personal: false,
  updatedAt: null,
  lastError: "<b>bad</b>",
};
const STATE = {
  tool: "analysis-chamber",
  refresh: () => {},
  askMain: () => {},
} as unknown as ListState;

const noop = () => {};

it("renders a run's question and error as text", () => {
  const html = renderToStaticMarkup(
    <RunRow run={RUN} state={STATE} isHidden={false} onHide={noop} onUnhide={noop} />,
  );
  expect(html).not.toContain("<img");
  expect(html).not.toContain("<b>");
  expect(html).toContain("&lt;img src=x onerror=alert(1)&gt;");
  expect(html).toContain("failed: &lt;b&gt;bad&lt;/b&gt;");
});

it.each([
  [false, ">Hide<", ">Unhide<"],
  [true, ">Unhide<", ">Hide<"],
])("with isHidden %s the row offers %s", (isHidden, offered, absent) => {
  const html = renderToStaticMarkup(
    <RunRow run={RUN} state={STATE} isHidden={isHidden} onHide={noop} onUnhide={noop} />,
  );
  expect(html).toContain(offered);
  expect(html).not.toContain(absent);
  expect(html.includes(">hidden<")).toBe(isHidden);
});
