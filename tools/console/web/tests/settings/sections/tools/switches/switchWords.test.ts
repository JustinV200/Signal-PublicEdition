// The Tools switches' words: the turn-off question, its answer label, the notes a flip
// leaves (ds1 5.1), and the switch rows the page reads.
import { describe, expect, it } from "vitest";
import { parseToolSwitches } from "../../../../../src/api";
import {
  offNote,
  offQuestion,
  planActive,
  onNote,
  turnOffAllLabel,
} from "../../../../../src/settings/sections/tools/switches/switchWords";

const NAMES = new Map([
  ["vault", "Vault"],
  ["browser", "Browser"],
  ["jobhunt", "Job hunt"],
]);

describe("switch words", () => {
  it.each([
    [["browser", "jobhunt"], "Turning Vault off also stops Browser and Job hunt, which need it."],
    [["browser"], "Turning Vault off also stops Browser, which needs it."],
  ])("asks before stopping %j", (dependents, words) => {
    expect(offQuestion("Vault", dependents, NAMES)).toBe(words);
  });

  it("words the answers and the notes", () => {
    expect(turnOffAllLabel(1)).toBe("Turn off both");
    expect(turnOffAllLabel(2)).toBe("Turn off all 3");
    expect(offNote("Vault", ["browser", "jobhunt"], NAMES)).toBe(
      "Vault, Browser and Job hunt are off.",
    );
    expect(onNote("Browser", ["vault"], NAMES)).toBe("Also turned on Vault, which Browser needs.");
    expect(onNote("Browser", [], NAMES)).toBe("Browser is on again with the same settings.");
  });
});

describe("planActive", () => {
  const vault = { id: "vault", dependents: ["browser"] };
  const alone = { id: "mail", dependents: [] };
  it.each([
    ["off with dependents asks and sends nothing", vault, false, { question: ["browser"] }],
    [
      "off with none sends no withDependents",
      alone,
      false,
      { request: { tool: "mail", active: false } },
    ],
    [
      "on turns on what it needs",
      vault,
      true,
      { request: { tool: "vault", active: true, withNeeds: true } },
    ],
  ])("%s", (_, row, isOn, expected) => {
    expect(planActive(row, isOn)).toEqual(expected);
  });
});

describe("parseToolSwitches", () => {
  it("keeps rows with an id and reads only the known switches", () => {
    const rows = parseToolSwitches({
      tools: [
        { id: "mail", name: "Mail", setUp: true, switches: ["active", "showTab", "other"] },
        { name: "no id" },
      ],
    });
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ id: "mail", setUp: true, active: true, showTab: false });
    expect(rows[0].switches).toEqual(["active", "showTab"]);
  });
});
