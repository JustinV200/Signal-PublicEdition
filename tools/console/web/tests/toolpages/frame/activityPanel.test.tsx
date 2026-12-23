// A page's activity filter narrows the Recent activity rows and says so under the heading.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { ActivityFilterSource } from "../../../src/toolpages";
import { ActivityPanel } from "../../../src/toolpages/frame/sheet/ActivityPanel";

const AT = "2026-12-14T13:00:00";
const ROWS = [
  { at: AT, kind: "mail", text: "5 new in personal", tags: { direction: "in" } },
  { at: AT, kind: "mail", text: "2 sent from personal", tags: { direction: "out" } },
];
const source = (keep: (row: { tags?: Readonly<Record<string, string>> }) => boolean) =>
  ({
    subscribe: () => () => {},
    current: () => ({ words: "personal · inbound", keep }),
  }) satisfies ActivityFilterSource;

describe("ActivityPanel with a page filter", () => {
  it.each([
    [
      source((row) => row.tags?.direction === "in"),
      ["Showing personal · inbound", "5 new in personal"],
      ["2 sent from"],
    ],
    [source(() => false), ["Nothing for personal · inbound"], ["5 new in personal"]],
  ])("filter %#", (filter, shown, hidden) => {
    const html = renderToStaticMarkup(
      <ActivityPanel
        tool="mail"
        name="Mail"
        part={{ data: { rows: ROWS, more: false }, error: null, at: 0 }}
        now={new Date(AT).getTime()}
        filter={filter}
      />,
    );
    shown.forEach((words) => expect(html).toContain(words));
    hidden.forEach((words) => expect(html).not.toContain(words));
  });
});
