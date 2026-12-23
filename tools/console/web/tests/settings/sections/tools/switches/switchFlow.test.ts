// One Tools flip: the note it leaves for each outcome, and a refusal that never throws.
import { describe, expect, it } from "vitest";
import type { ToolSwitchRequest, ToolSwitchResult, ToolSwitchRow } from "../../../../../src/api";
import {
  mergeSwitchRows,
  runFlip,
} from "../../../../../src/settings/sections/tools/switches/switchFlow";
import { planActive } from "../../../../../src/settings/sections/tools/switches/switchWords";

const NAMES = new Map([
  ["vault", "Vault"],
  ["browser", "Browser"],
  ["mail", "Mail"],
]);

function reply(over: Partial<ToolSwitchResult>): ToolSwitchResult {
  return {
    active: true,
    showTab: true,
    switched: [],
    reloaded: true,
    reloadError: "",
    rows: [],
    ...over,
  };
}

describe("runFlip", () => {
  const onRequest = (
    planActive({ id: "browser", dependents: [] }, true) as { request: ToolSwitchRequest }
  ).request;
  it.each<[string, ToolSwitchRequest, ToolSwitchResult, string]>([
    [
      "off with dependents",
      { tool: "vault", active: false, withDependents: true },
      reply({ switched: ["vault", "browser"] }),
      "Vault and Browser are off.",
    ],
    [
      "on with needs",
      onRequest,
      reply({ switched: ["browser", "vault"] }),
      "Also turned on Vault, which Browser needs.",
    ],
    [
      "reload failed",
      { tool: "vault", active: true },
      reply({ switched: ["vault"], reloaded: false, reloadError: "daemon down" }),
      "Vault is on again with the same settings. Agents couldn't be reloaded: daemon down. They keep their old tools until they restart.",
    ],
    ["show tab", { tool: "mail", showTab: false }, reply({}), "Show tab is off."],
  ])("%s", async (_name, body, result, note) => {
    const sent: ToolSwitchRequest[] = [];
    const outcome = await runFlip(
      async (request) => {
        sent.push(request);
        return result;
      },
      body,
      NAMES.get(body.tool) ?? body.tool,
      NAMES,
    );
    expect(outcome).toEqual({ note, failure: null, rows: [] });
    expect(sent).toEqual([body]);
    if (body === onRequest) expect(body.withNeeds).toBe(true);
  });

  it("words a refusal and carries the error", async () => {
    const refusal = new Error("turn browser Active on first: Show tab only works while it's on");
    const outcome = await runFlip(
      () => Promise.reject(refusal),
      { tool: "browser", showTab: true },
      "Browser",
      NAMES,
    );
    expect(outcome.note).toBe(`Not changed: ${refusal.message}`);
    expect(outcome.failure).toBe(refusal);
  });

  it("a failed flip returns no rows and says why; a good one returns the reply rows", async () => {
    const row = (id: string, showTab: boolean): ToolSwitchRow => ({
      id,
      name: id,
      setUp: true,
      active: true,
      showTab,
      needs: [],
      dependents: [],
      switches: ["active", "showTab"],
    });
    const body: ToolSwitchRequest = { tool: "mail", showTab: false };
    const good = await runFlip(
      async () => reply({ rows: [row("mail", false)] }),
      body,
      "Mail",
      NAMES,
    );
    const bad = await runFlip(() => Promise.reject(new Error("busy")), body, "Mail", NAMES);
    expect(good.rows).toEqual([row("mail", false)]);
    expect(bad).toMatchObject({ rows: [], note: "Not changed: busy" });
    const merged = mergeSwitchRows([row("vault", true), row("mail", true)], good.rows);
    expect(merged.map((r) => [r.id, r.showTab])).toEqual([
      ["vault", true],
      ["mail", false],
    ]);
  });
});
