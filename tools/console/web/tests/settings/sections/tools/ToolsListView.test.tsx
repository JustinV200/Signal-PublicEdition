// Settings > Tools' list as markup: each row's switches, Fix, Open page and badge chip, the
// registry groups, and the turn-off question (which sends nothing until answered).
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { ToolHealth, ToolSwitchRow } from "../../../../src/api";
import { ToolsListView } from "../../../../src/settings/sections/tools/ToolsListView";
import { StoreProvider } from "../../../../src/state";
import type { ToolSwitches } from "../../../../src/settings/sections/tools/switches";

/** A set-up, wired, Active tool's health row, with `over` changed. */
function health(id: string, name: string, group: string, over: Partial<ToolHealth> = {}) {
  return {
    id,
    name,
    group,
    platform: "",
    supportedHere: true,
    setupStatus: "done",
    state: "active",
    words: "",
    fix: "",
    command: "",
    wired: true,
    active: true,
    ...over,
  } as ToolHealth;
}

/** A tool's switch row, with `over` changed. */
function switchRow(id: string, name: string, over: Partial<ToolSwitchRow> = {}): ToolSwitchRow {
  return {
    id,
    name,
    setUp: true,
    active: true,
    showTab: true,
    needs: [],
    dependents: [],
    switches: ["active", "showTab"],
    ...over,
  };
}

// Registry order, so the markup's rows come in this order too (grouped: Core, Everyday, Extras).
const ROWS = [
  health("console", "Console", "Core"),
  health("mail", "Gmail", "Everyday", { state: "down", fix: "Sign in again." }),
  health("vault", "Vault", "Everyday", { active: false }),
  health("browser", "Browser", "Everyday"),
  health("sessions", "Sessions", "Extras"),
  health("rcs", "Texts", "", { state: "not_set_up", setupStatus: "not set up", wired: false }),
];
const ORDER = ROWS.map((row) => row.id);
const SWITCH_ROWS = [
  switchRow("mail", "Mail"),
  switchRow("vault", "Vault", { active: false, dependents: [] }),
  switchRow("browser", "Browser", { showTab: false, needs: ["vault"] }),
  switchRow("sessions", "Sessions", { switches: ["showTab"] }),
];

/** A fake of the hook's state, with `over` changed. */
function fakeSwitches(over: Partial<ToolSwitches> = {}): ToolSwitches {
  return {
    rows: new Map(SWITCH_ROWS.map((row) => [row.id, row])),
    names: new Map(SWITCH_ROWS.map((row) => [row.id, row.name])),
    error: null,
    pending: {},
    optimistic: {},
    notes: {},
    question: null,
    setActive: vi.fn(),
    setShowTab: vi.fn(),
    answer: vi.fn(),
    ...over,
  };
}

function render(sw: ToolSwitches): string {
  return renderToStaticMarkup(
    <StoreProvider loginKey={null} startAt={{ view: "system", tool: null, agent: null }}>
      <ToolsListView
        rows={ROWS}
        sw={sw}
        addButton={{ pending: false }}
        onAdd={vi.fn()}
        badges={new Map([["browser", "2 new"]])}
        pageName={(id) => ({ browser: "Browser", vault: "Vault", mail: "Mail" })[id] ?? null}
        onOpenPage={vi.fn()}
      />
    </StoreProvider>,
  );
}

/** The markup of the row for `tool`. */
function rowOf(html: string, tool: string): string {
  return html.split("<li").slice(1)[ORDER.indexOf(tool)];
}

describe("ToolsListView", () => {
  it.each<[string, string[], string[]]>([
    // Active off: Show tab reads Off, whatever was saved (A1-09).
    [
      "vault",
      ['title="turn Active on first"', "disabled", "Off", "Open page"],
      ['aria-checked="true"'],
    ],
    [
      "browser",
      ["2 new", "This tab is hidden, so its badge shows here", "Open page"],
      ["turn Active on first", "tab:"],
    ],
    ["mail", ["Fix", "Down", "tab: Mail"], []],
    ["sessions", ["always on: it runs main and the managers"], []],
    ["rcs", [">Set up<"], ['role="switch"', "Open page"]],
  ])("row %s", (tool, mustContain, mustNotContain) => {
    const row = rowOf(render(fakeSwitches()), tool);
    for (const text of mustContain) expect(row).toContain(text);
    for (const text of mustNotContain) expect(row).not.toContain(text);
  });

  it("groups rows by the registry group", () => {
    const html = render(fakeSwitches());
    const heads = [...html.matchAll(/<h3[^>]*>([^<]+)<\/h3>/g)].map((match) => match[1]);
    expect(heads).toEqual(["Core", "Everyday", "Extras"]);
    // A tool with no known group lands under Extras, after its head.
    expect(html.indexOf("Texts")).toBeGreaterThan(html.indexOf("Extras</h3>"));
  });

  it("asks before turning off a tool others need, and shows the last note", () => {
    const sw = fakeSwitches({
      question: { tool: "vault", dependents: ["browser"] },
      notes: { mail: "Also turned on Vault, which Browser needs." },
    });
    const html = render(sw);
    for (const text of [
      "Turning Vault off also stops Browser, which needs it.",
      "Turn off both",
      "Keep Vault on",
      "Also turned on Vault, which Browser needs.",
    ]) {
      expect(html).toContain(text);
    }
    expect(sw.setActive).not.toHaveBeenCalled();
    expect(sw.answer).not.toHaveBeenCalled();
  });
});
