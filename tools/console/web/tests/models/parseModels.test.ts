// The models block of /api/state: the ceiling is read when present, and null from an older server.
import { describe, expect, it } from "vitest";
import { parseServerState } from "../../src/api/parse";

const BASE = {
  orchestrator: { next: { model: null, effort: "high" } },
  choices: { orchestrator: { model: [null, "opus"], effort: [null, "low"] } },
};

function modelsOf(models: unknown) {
  const body = { voice: { running: false }, board: { saves: [] }, models };
  return parseServerState(body).models;
}

describe("parseServerState models.agents", () => {
  it.each([
    [
      "the ceiling is read",
      {
        agents: { ceiling: "sonnet", unreadable: true },
        choices: { ...BASE.choices, agents: { ceiling: [null, "haiku", "sonnet"] } },
      },
      { ceiling: "sonnet", unreadable: true },
      [null, "haiku", "sonnet"],
    ],
    ["an older server has none", {}, null, undefined],
  ])("%s", (_name, extra, agents, list) => {
    const models = modelsOf({ ...BASE, ...extra });
    expect(models?.agents).toEqual(agents);
    expect(models?.choices.agents?.ceiling).toEqual(list);
  });
});
