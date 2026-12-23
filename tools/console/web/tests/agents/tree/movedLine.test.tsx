// An agent moved off a local model says so under its row, with a mark and words.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AgentRow } from "../../../src/agents/tree/AgentRow";
import type { AgentNode } from "../../../src/api";
import { initialState } from "../../../src/state";
import { mainTree } from "../../state/serverFixture";

vi.mock("../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ state: initialState, dispatch: () => {} }),
}));

const WHY = "Moved from example-27b, local: its context was full.";
const BASE = mainTree().main as AgentNode;
const row = (node: AgentNode) =>
  renderToStaticMarkup(<AgentRow node={node} isSelected={false} now={0} onPick={() => {}} />);

describe("the moved line", () => {
  it("shows the reason", () => {
    expect(row({ ...BASE, role: "helper", movedWhy: WHY })).toContain(WHY);
  });

  it("is absent for an agent that wasn't moved", () => {
    expect(row(BASE)).not.toContain("Moved from");
  });
});
