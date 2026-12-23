// The subagents toggle as markup: the count in words, aria-expanded and aria-controls to an
// always-present list, collapsed unless saved open, nothing for none.
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SubagentFold } from "../../src/agents";

afterEach(() => vi.unstubAllGlobals());

function render(count: number, saved: string | null): string {
  vi.stubGlobal("localStorage", { getItem: () => saved });
  return renderToStaticMarkup(
    <SubagentFold agentId="mgr-1" agentName="Job apps" count={count} listClassName="subs">
      <li>row</li>
    </SubagentFold>,
  );
}

describe("SubagentFold", () => {
  it.each([
    [1, null, "1 subagent", false],
    [3, '["mgr-1"]', "3 subagents", true],
  ])("count %s saved %s shows %s, open %s", (count, saved, words, isOpen) => {
    const html = render(count, saved);
    expect(html).toContain(`>${words}<`);
    expect(html).toContain(`aria-expanded="${isOpen}"`);
    const listId = /aria-controls="([^"]+)"/.exec(html)?.[1];
    expect(listId).toBeTruthy();
    const listTag = new RegExp(`<ul id="${listId}"[^>]*>`).exec(html)?.[0] ?? "";
    expect(listTag).not.toBe("");
    expect(/\shidden/.test(listTag)).toBe(!isOpen);
  });

  it("renders nothing for no subagents", () => {
    expect(render(0, null)).toBe("");
  });
});
