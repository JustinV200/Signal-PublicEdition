// The tree's model button and panels: the reason they show, which rows can be pressed and why
// not, what is left out, and where there is no button at all.
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ModelButton, modelText } from "../../../src/agents/model";
import {
  shownOptions,
  subagentChoices,
  switchFailedWords,
} from "../../../src/agents/model/modelWords";
import { OptionGroup } from "../../../src/agents/model/OptionGroup";
import { PanelView } from "../../../src/agents/model/PanelView";
import { nextRow } from "../../../src/agents/model/rowKeys";
import { SubagentForm } from "../../../src/agents/model/SubagentForm";
import { AgentRow } from "../../../src/agents/tree/AgentRow";
import { parseTree } from "../../../src/api";
import type { AgentNode, ModelGroup, ModelMenu, ModelOption } from "../../../src/api";
import { StoreProvider } from "../../../src/state";
import { mainTree } from "../../state/serverFixture";

const option = (ref: string, extra: Partial<ModelOption> = {}): ModelOption => ({
  ref,
  label: ref,
  tier: null,
  how: "live",
  isCurrent: false,
  refused: null,
  note: null,
  ...extra,
});

const group = (options: ModelOption[], extra: Partial<ModelGroup> = {}): ModelGroup => ({
  source: "claude",
  title: "Claude",
  how: "live",
  refused: null,
  options,
  ...extra,
});

const node: AgentNode = {
  ...(mainTree().main as AgentNode),
  source: "claude",
  modelLabel: "Sonnet",
  modelWhy: "Small job.",
  modelSwitch: null,
};

const view = (menu: ModelMenu) =>
  renderToStaticMarkup(
    <PanelView
      node={node}
      menu={menu}
      error={null}
      onRetry={() => {}}
      savingLabel={null}
      failure={null}
      activeRef={null}
      onRowFocus={() => {}}
      onPick={() => {}}
    />,
  );

const rows = (options: ModelOption[]) =>
  renderToStaticMarkup(
    <OptionGroup
      group={group(options)}
      isOff={false}
      activeRef={null}
      onRowFocus={() => {}}
      onPick={() => {}}
    />,
  );

function inStore(element: ReactNode): string {
  return renderToStaticMarkup(<StoreProvider loginKey={null}>{element}</StoreProvider>);
}

describe("model menu", () => {
  it("shows label and reason", () => {
    const html = view({ usage: "Claude weekly 74% used.", refused: null, groups: [] });
    expect(html).toContain("Why Sonnet");
    expect(html).toContain("Small job.");
    expect(html).toContain("Usage: Claude weekly 74% used.");
    // An older daemon names no label: the stored name stands in.
    expect(modelText({ model: "opus", modelLabel: null })).toBe("opus");
    expect(modelText({ model: null, modelLabel: null })).toBe("model unknown");
  });

  it("row is not inside the row button", () => {
    vi.stubGlobal("localStorage", { getItem: () => null });
    const html = renderToStaticMarkup(
      <AgentRow
        node={node}
        isSelected={false}
        now={0}
        onPick={() => {}}
        isModelInMeta={false}
        renderActions={() => (
          <ModelButton
            label="Sonnet"
            who="main"
            isOpen={false}
            onOpenChange={() => {}}
            panel={() => null}
          />
        )}
      />,
    );
    const rowEnd = html.indexOf("</button>");
    expect(html.indexOf("the model of main")).toBeGreaterThan(rowEnd);
    expect(html.slice(0, rowEnd)).not.toContain("Sonnet");
    vi.unstubAllGlobals();
  });

  it("refused choice says why and is focusable", () => {
    const why = "Above the highest model agents may use (opus).";
    const html = rows([option("fable", { refused: why })]);
    expect(html).toContain(why);
    expect(html).toContain('aria-disabled="true"');
    expect(html).not.toContain(' disabled=""');
  });

  it("first four plus the current one", () => {
    const options = ["a", "b", "c", "d", "e", "f"].map((ref) =>
      option(ref, { isCurrent: ref === "f" }),
    );
    expect(shownOptions(options, false).map((shown) => shown.ref)).toEqual([
      "a",
      "b",
      "c",
      "d",
      "f",
    ]);
    expect(shownOptions(options, true)).toHaveLength(6);
    expect(rows(options)).toContain("Show 1 more");
  });

  it("usage null is left out", () => {
    expect(view({ usage: null, refused: null, groups: [] })).not.toContain("Usage:");
  });

  it("rowKeys stops at the ends", () => {
    expect(nextRow("ArrowUp", 0, 3)).toBe(0);
    expect(nextRow("ArrowDown", 2, 3)).toBe(2);
    expect(nextRow("ArrowDown", 0, 3)).toBe(1);
    expect(nextRow("Home", 2, 3)).toBe(0);
    expect(nextRow("End", 0, 3)).toBe(2);
    expect(nextRow("Enter", 0, 3)).toBeNull();
  });

  it("finished subagent has no button", () => {
    vi.stubGlobal("localStorage", { getItem: () => null });
    const sub = (id: string, state: string) => ({
      id,
      kind: "Explore",
      description: id,
      state,
      progress: "",
      model: "sonnet",
      modelLabel: "Sonnet",
    });
    const html = renderToStaticMarkup(
      <AgentRow
        node={{ ...node, subagents: [sub("going", "running"), sub("over", "done")] }}
        isSelected={false}
        now={0}
        onPick={() => {}}
        renderSubActions={(_agent, shown) => <b>button for {shown.id}</b>}
      />,
    );
    expect(html).toContain("button for going");
    expect(html).not.toContain("button for over");
    vi.unstubAllGlobals();
  });

  it("no subagent model left shows the reason and no buttons", () => {
    const why = "Claude is off in Settings > Models.";
    const menu: ModelMenu = {
      usage: null,
      refused: null,
      groups: [group([option("sonnet")], { refused: why })],
    };
    expect(subagentChoices(menu)).toEqual({ choices: [], reason: why });
    const sub = {
      id: "s1",
      kind: "Explore",
      description: "Find it",
      state: "running",
      progress: "",
      model: "sonnet",
      modelLabel: "Sonnet",
    };
    const html = inStore(<SubagentForm parent={node} sub={sub} menu={menu} />);
    expect(html).toContain("Claude is off in Settings &gt; Models.");
    expect(html).not.toContain("<button");
    expect(html).not.toContain("<select");
  });

  it("older daemon still parses", () => {
    const old = {
      id: "main-1",
      role: "main",
      name: "main",
      state: "idle",
      is_live: true,
      model: "opus",
      subagents: [{ id: "s1", kind: "task", description: "", state: "running", progress: "" }],
    };
    const main = parseTree({ tree: { main: old, managers: [] } }).main;
    expect(main).toMatchObject({ model: "opus", modelLabel: null, modelWhy: null, source: null });
    expect(main?.subagents[0]).toMatchObject({ model: null, modelLabel: null });
  });
});

describe("switchFailedWords", () => {
  it("says a refused switch failed, and a slow one isn't settled", () => {
    expect(switchFailedWords("No.", "Sonnet")).toBe("Couldn't switch: No. Still on Sonnet.");
    const slow = switchFailedWords("the sessions daemon sent no usable reply", "Sonnet");
    expect(slow).toContain("may still happen");
    expect(slow).not.toContain("Still on");
  });
});
