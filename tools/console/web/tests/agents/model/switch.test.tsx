// Moving an agent to another source: what is asked first, what is off while it runs, and the
// line under the row, which comes with the tree and so survives a reload.
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AgentHead } from "../../../src/agents";
import { restartQuestion } from "../../../src/agents/model/modelWords";
import { AgentRow } from "../../../src/agents/tree/AgentRow";
import { parseTree } from "../../../src/api";
import type { AgentNode } from "../../../src/api";
import { HomeTree } from "../../../src/shell/home/tree/HomeTree";
import type * as State from "../../../src/state";
import { ConfirmInPlace } from "../../../src/ui";
import { mainTree } from "../../state/serverFixture";

const LINE = vi.hoisted(() => "Switching to warm, local: writing notes…");

vi.mock("../../../src/state", async (importOriginal) => {
  const real = await importOriginal<typeof State>();
  const { mainTree } = await import("../../state/serverFixture");
  const tree = mainTree({
    modelLabel: "Sonnet",
    modelSwitch: { toLabel: "warm, local", state: "writing_notes", text: LINE },
  });
  const state = { ...real.initialState, agents: { ...real.initialState.agents, tree } };
  return { ...real, useStore: () => ({ state, dispatch: () => {} }) };
});

const main = mainTree().main as AgentNode;

const row = (node: AgentNode, actions?: (node: AgentNode) => ReactNode) =>
  renderToStaticMarkup(
    <ul>
      <AgentRow node={node} isSelected={false} now={0} onPick={() => {}} renderActions={actions} />
    </ul>,
  );

const buttonsNamed = (html: string, name: RegExp) =>
  (html.match(/<button[^>]*>.*?<\/button>/g) ?? []).filter((button) => name.test(button));

describe("moving to another source", () => {
  it("question at the foot", () => {
    const question = restartQuestion({ name: "Weekly plan", role: "manager" }, "warm, local");
    expect(question).toBe(
      "Restart Weekly plan on warm, local? It writes notes, then starts again from them. Its " +
        "files and work stay. This conversation doesn't carry over, and commands it left " +
        "running in the background stop.",
    );
    const html = renderToStaticMarkup(
      <ConfirmInPlace question={question} onYes={() => {}} onNo={() => {}} />,
    );
    expect(html).toContain('role="group"');
    expect(html.indexOf("Yes")).toBeLessThan(html.lastIndexOf("No"));
  });

  it("button off while switching", () => {
    const [button] = buttonsNamed(renderToStaticMarkup(<HomeTree />), /Sonnet/).filter((one) =>
      one.includes("the model of"),
    );
    expect(button).toContain('aria-disabled="true"');
    const head = renderToStaticMarkup(<AgentHead />);
    expect(buttonsNamed(head, /Clear/)[0]).toContain('aria-disabled="true"');
    expect(head).toContain("switching models.");
  });

  it("line shown on reload", () => {
    const wire = { to_label: "warm, local", state: "writing_notes", text: LINE };
    const node = parseTree({ tree: { main: { id: "m", model_switch: wire } } }).main as AgentNode;
    expect(row(node)).toContain(LINE);
    expect(renderToStaticMarkup(<HomeTree />)).toContain(LINE);
    // An older daemon, and an agent nothing happened to, have no line.
    const plain = parseTree({ tree: { main: { id: "m" } } }).main as AgentNode;
    expect(plain.modelSwitch).toBeNull();
    expect(row(plain)).not.toContain('role="status"');
  });

  it("phone has the line and no button", () => {
    const node: AgentNode = {
      ...main,
      modelSwitch: { toLabel: "warm, local", state: "failed", text: "Couldn't switch." },
    };
    const html = row(node);
    expect(html).toContain("Couldn&#x27;t switch.");
    expect(html).not.toContain("the model of");
    expect(renderToStaticMarkup(<AgentHead showModelReason />)).toContain(LINE);
    expect(renderToStaticMarkup(<AgentHead />)).not.toContain(LINE);
  });
});
