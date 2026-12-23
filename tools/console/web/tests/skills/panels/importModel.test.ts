// The Import panel's rules: what a name clash says (the server decides whether Replace is
// allowed) and which new names are valid.
import { describe, expect, it } from "vitest";
import type { CatalogSkill } from "../../../src/api/skills";
import { clashWords, renameProblem } from "../../../src/skills/panels/importModel";

function row(name: string, source: string): CatalogSkill {
  return {
    name,
    description: "",
    summary: "",
    summaryFromDescription: false,
    source,
    path: "",
    valid: true,
    unique: true,
    problem: "",
  };
}

describe("clashWords", () => {
  it.each([
    [
      row("ponytail", "repo"),
      false,
      "is already a Signal skill.",
      "rename this one",
      "Replace Yours: ponytail",
    ],
    [row("mine", "user"), true, "is already one of Yours.", "", "Replace Yours: mine"],
    [null, true, "already waiting under Not approved", "", "Replace the waiting import"],
  ])("follows canReplace (%#)", (holder, canReplace, headline, off, label) => {
    const name = holder?.name ?? "waiting-one";
    const words = clashWords({ name, canReplace }, holder ? [holder] : []);
    expect(words.headline).toContain(headline);
    expect(words.replaceOff).toContain(off);
    expect(words.replaceLabel).toBe(label);
  });
});

describe("renameProblem", () => {
  it.each([
    ["ponytail-2", false],
    ["My_Skill", true],
    ["", true],
    ["a".repeat(65), true],
  ])("%s", (name, isBad) => {
    expect(renameProblem(name) !== "").toBe(isBad);
  });
});
