// The phone's conversation head: why the agent runs on its model, in text, with nothing to
// switch it (that is on the PC only).
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AgentHead } from "../../src/agents";
import type * as State from "../../src/state";

vi.mock("../../src/state", async (importOriginal) => {
  const real = await importOriginal<typeof State>();
  const { mainTree } = await import("../state/serverFixture");
  const tree = mainTree({ model: "opus", modelLabel: "Opus", modelWhy: "Your pick." });
  const state = { ...real.initialState, agents: { ...real.initialState.agents, tree } };
  return { ...real, useStore: () => ({ state, dispatch: () => {} }) };
});

describe("phone head", () => {
  it("head shows the reason and no model button", () => {
    const html = renderToStaticMarkup(<AgentHead showModelReason />);
    expect(html).toContain("Opus: Your pick.");
    expect(html).not.toContain("the model of");
    expect(html).not.toContain("aria-controls");
    expect(renderToStaticMarkup(<AgentHead />)).not.toContain("Your pick.");
  });
});
