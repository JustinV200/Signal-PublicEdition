// The lists the composer shows: what `/` filters and ranks, which rows are
// greyed (and skipped by the keys), and the Skills list's tags.
import { describe, expect, it } from "vitest";
import {
  bestKey,
  commandGroup,
  moveKey,
  pickableKeys,
  skillsGroups,
  slashGroups,
} from "../../../../src/shell/home/composer/items/menuItems";
import { HANDED_ON_TITLE } from "../../../../src/shell/home/composer/items/menuItems";
import type { MenuGroup } from "../../../../src/shell/home/composer/items/menuItems";
import type { AgentNode } from "../../../../src/api";
import { agentIn, ROWS } from "./fixture";

const CONTEXT_WORDS = "Agent 'codex' can't do /context.";
const UNSUPPORTED_CONTEXT = ROWS.map((row) =>
  row.name === "context" ? { ...row, supported: false, reason: CONTEXT_WORDS } : row,
);

const names = (group: MenuGroup | undefined) => group?.items.map((item) => item.name) ?? [];
const SKILL_NAMES = [
  "code-review",
  "My_Skill",
  "ponytail",
  "ponytail",
  "security-review",
  "skill-creator",
];
const COMMAND_NAMES = [
  "clear",
  "compact",
  "model",
  "stop",
  "context",
  "cost",
  "help",
  "review",
  "init",
];

describe("slashGroups", () => {
  it.each([
    ["", SKILL_NAMES, COMMAND_NAMES, "code-review"],
    ["re", ["code-review", "security-review", "skill-creator"], ["review"], "review"],
    ["mod", ["ponytail", "ponytail"], ["model"], "model"],
    ["he", [], ["help"], "help"],
    ["zzz", [], [], null],
  ])("filters, ranks and selects the best match for /%s", (query, skills, commands, best) => {
    const groups = slashGroups(ROWS, query, agentIn("idle"), "Main");
    expect(names(groups.find((group) => group.title === "SKILLS"))).toEqual(skills);
    expect(names(groups.find((group) => group.title === "COMMANDS · Main"))).toEqual(commands);
    const bestItem = groups.flatMap((g) => g.items).find((item) => item.key === bestKey(groups));
    expect(bestItem?.name ?? null).toBe(best);
    if (query === "") expect(groups.map((g) => g.title)).toEqual(["SKILLS", "COMMANDS · Main"]);
  });

  it.each([
    ["idle", "stop", "Main is idle, nothing to stop"],
    ["working", "clear", "Main is working: stop it first"],
    ["working", "stop", null],
    ["idle", "My_Skill", "Names use a-z, 0-9 and - (1 to 64 characters)."],
    ["idle", "context", CONTEXT_WORDS, UNSUPPORTED_CONTEXT],
  ] as const)("a %s agent: /%s is %j", (state, name, reason, rows = ROWS) => {
    const groups = slashGroups(rows, "", agentIn(state), "Main");
    const all = groups.flatMap((g) => g.items);
    const item = all.find((i) => i.name === name);
    expect(item?.disabledReason).toBe(reason);
    if (reason === null) return;
    // Typed in full, a greyed row takes the best match: Enter can't pick a weaker one (A2-02).
    expect(bestKey(slashGroups(rows, name, agentIn(state), "Main"))).toBeNull();
    const keys = pickableKeys(groups);
    expect(keys).not.toContain(item?.key);
    // Down from the enabled row before it never lands on the greyed row.
    const before = all.slice(0, all.indexOf(item!)).map((i) => i.key);
    const from = before.reverse().find((key) => keys.includes(key)) ?? null;
    expect(moveKey(keys, from, 1)).not.toBe(item?.key);
  });

  it("heads SKILLS with where a skill goes while a manager is shown", () => {
    const manager = {
      ...agentIn("idle"),
      id: "mgr-1",
      role: "manager",
      name: "Job apps",
    } as AgentNode;
    expect(slashGroups(ROWS, "", manager, "Job apps")[0].title).toBe(HANDED_ON_TITLE);
    expect(skillsGroups(ROWS, manager)[0].title).toBe(HANDED_ON_TITLE);
  });
});

describe("skillsGroups", () => {
  it("lists skills only, by name, with a tag only on shared names", () => {
    const [group] = skillsGroups(ROWS);
    expect(names(group)).toEqual(SKILL_NAMES);
    const tags = group.items.map((item) => item.tag?.word ?? null);
    expect(tags).toEqual([null, null, "Signal", "Yours", null, null]);
  });
});

describe("commandGroup", () => {
  const ponytail = ROWS.find((row) => row.name === "ponytail")!;
  const off = { ...ponytail, supported: false, reason: "Owner or manager only", path: "room" };

  it("commandGroup greys a row with its own reason and the keys skip it", () => {
    const group = commandGroup("ROOM SKILLS", [off], "");
    expect(group.title).toBe("ROOM SKILLS");
    expect(group.items[0].disabledReason).toBe("Owner or manager only");
    expect(pickableKeys([group])).toEqual([]);
  });

  it("an enabled skill wins over a greyed one of the same name", () => {
    const groups = [commandGroup("ROOM", [off], "pony"), commandGroup("YOURS", [ponytail], "pony")];
    expect(bestKey(groups)).toBe(groups[1].items[0].key);
  });
});
