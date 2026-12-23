// A tool group's row: collapsed with its words, its hostile text kept as text (G1).
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import {
  groupTitle,
  summarizeGroup,
} from "../../../../src/toolpages/schedule/scheduler/data/groups";
import type { ToolGroup } from "../../../../src/toolpages/schedule/scheduler/data/groups";
import { ToolGroupRow } from "../../../../src/toolpages/schedule/scheduler/list/groups";
import { at, makeRow } from "./fixture";

const part = (id: string, extra = {}) =>
  makeRow({
    source: "tool",
    key: `tool:trading-desk:${id}`,
    id,
    tool: "trading-desk",
    sourceLabel: "<img src=x>",
    name: id,
    item: null,
    itemId: null,
    ...extra,
  });

describe("ToolGroupRow", () => {
  it("renders collapsed with its words, and its text as text", () => {
    const parts = [
      part("open", { nextRun: at(1, 9) }),
      part("close", { state: "paused" }),
      part("wake", { lastRun: { at: at(0, 8), result: "failed", reason: "", link: null } }),
      part("bell"),
    ];
    const group: ToolGroup = {
      kind: "group",
      key: "group:trading-desk",
      tool: "trading-desk",
      title: groupTitle(parts),
      parts,
      summary: summarizeGroup(parts),
    };
    const html = renderToStaticMarkup(
      <ToolGroupRow
        group={group}
        isOpen={false}
        onToggle={() => {}}
        pinnedKey={null}
        now={new Date(2026, 11, 15, 14, 5)}
        nameOf={(id) => id}
        actions={{
          pending: new Map(),
          failed: new Map(),
          queued: new Map(),
          act: async () => {},
          actAll: async () => {},
        }}
        nav={{ openAgent: () => {}, openBrief: () => {}, openSettings: () => {} }}
        onEdit={() => {}}
        writesOff={undefined}
        platform="windows"
      />,
    );
    expect(html).toContain('aria-expanded="false"');
    expect(html).toMatch(/<ul id="sched-group-trading-desk"[^>]* hidden=""/);
    expect(html).toContain('aria-controls="sched-group-trading-desk"');
    expect(html).toContain("4 parts · next tomorrow");
    expect(html).toContain("1 paused");
    expect(html).toContain("1 failing");
    expect(html).not.toContain("<img");
  });
});
