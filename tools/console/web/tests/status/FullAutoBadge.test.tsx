// The FULL AUTO badge follows this PC's full auto unless a caller says otherwise.
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FullAutoBadge } from "../../src/status/brand/FullAutoBadge";

const local = vi.hoisted(() => ({ fullAuto: false }));
vi.mock("../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ state: { agents: local } }),
}));

beforeEach(() => {
  local.fullAuto = false;
});

describe("FullAutoBadge", () => {
  it("with no props it follows local full auto", () => {
    expect(renderToStaticMarkup(<FullAutoBadge />)).toBe("");
    local.fullAuto = true;
    expect(renderToStaticMarkup(<FullAutoBadge />)).toContain("FULL AUTO");
  });

  it("on overrides local full auto both ways", () => {
    expect(renderToStaticMarkup(<FullAutoBadge on />)).toContain("FULL AUTO");
    local.fullAuto = true;
    expect(renderToStaticMarkup(<FullAutoBadge on={false} />)).toBe("");
  });

  it("title and small apply", () => {
    const html = renderToStaticMarkup(<FullAutoBadge on title="Room runs on its own" small />);
    expect(html).toContain('title="Room runs on its own"');
    expect(html).toMatch(/class="[^"]*small/);
  });
});
