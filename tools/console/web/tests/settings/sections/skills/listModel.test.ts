// The Skills list's rules: group order, search, row notes and the header's counts.
import { describe, expect, it } from "vitest";
import type { AgentNode } from "../../../../src/api";
import type { CatalogSkill, PendingImport } from "../../../../src/api/skills";
import {
  headerWords,
  installedWithWords,
  makingRows,
  rowNote,
  rowSource,
  skillGroups,
} from "../../../../src/settings/sections/skills/list/listModel";

function skill(name: string, source: string, extra: Partial<CatalogSkill> = {}): CatalogSkill {
  return {
    name,
    description: `${name} does things`,
    summary: "",
    summaryFromDescription: false,
    source,
    path: `/${source}/${name}`,
    valid: true,
    unique: true,
    problem: "",
    ...extra,
  };
}
function waiting(name: string, importedAt: number): PendingImport {
  return { name, source: `folder C:\\${name}`, importedAt, problem: "" };
}
function manager(id: string, branch: string): AgentNode {
  return { id, name: id, branch, progressPct: 40 } as AgentNode;
}

const CATALOG = [skill("zeta", "user"), skill("alpha", "repo"), skill("review", "user")];
const PENDING = [waiting("old-one", 1), waiting("new-one", 2)];
const MAKING = makingRows({
  main: null,
  managers: [manager("s1", "scratch/skill-x"), manager("m1", "mgr/other")],
});

describe("a tool's skill", () => {
  it("shows as Signal's own, says which tool installed it and is found by that tool's name", () => {
    const tool = skill("whiteboard-design", "user", { installedWith: "Projector whiteboard" });
    expect(rowSource(tool)).toBe("repo");
    expect(installedWithWords(tool)).toBe("installed with Projector whiteboard");
    const groups = skillGroups({
      catalog: [tool, skill("zeta", "user")],
      pending: [],
      making: [],
      query: "projector whiteboard",
    });
    expect(groups.skills).toEqual([tool]);
  });
});

describe("skillGroups", () => {
  it("puts Making and Not approved before Skills, newest import first, skills by name", () => {
    expect(MAKING).toEqual([{ id: "s1", name: "s1", pct: 40 }]);
    const groups = skillGroups({ catalog: CATALOG, pending: PENDING, making: MAKING, query: "" });
    expect(groups.making).toHaveLength(1);
    expect(groups.pending.map((row) => row.name)).toEqual(["new-one", "old-one"]);
    expect(groups.skills.map((row) => row.name)).toEqual(["alpha", "review", "zeta"]);
  });

  it.each([
    ["review", 1, 0],
    ["yours", 2, 0],
    ["not approved", 0, 2],
    ["zzz", 0, 0],
  ])("search %s filters every group", (query, skills, pending) => {
    const groups = skillGroups({ catalog: CATALOG, pending: PENDING, making: [], query });
    expect(groups.skills).toHaveLength(skills);
    expect(groups.pending).toHaveLength(pending);
    expect(groups.isNoMatch).toBe(query === "zzz");
  });
});

describe("rowNote", () => {
  const twins = [
    skill("ponytail", "repo", { unique: false }),
    skill("ponytail", "user", { unique: false }),
  ];
  it.each([
    [
      twins[1],
      "Same name as the Signal skill. The picker and the / menu show both, with their source.",
    ],
    [skill("My_Skill", "user", { valid: false, problem: "bad name" }), "bad name"],
    [skill("fine", "user"), ""],
  ])("%#", (row, note) => {
    expect(rowNote(row, [...twins, row])).toBe(note);
  });
});

describe("headerWords", () => {
  it("reads while loading, then counts skills and what is not approved", () => {
    const loading = { catalog: null, pending: null, making: [], isLoading: true };
    expect(headerWords(loading)).toBe("reading your skills…");
    const counts = { catalog: [skill("a", "user")], pending: [waiting("b", 1)], making: MAKING };
    expect(headerWords({ ...counts, isLoading: false })).toBe("1 skill · 2 not approved");
  });
});
