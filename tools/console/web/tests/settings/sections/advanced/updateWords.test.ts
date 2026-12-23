// The Updates card's words: each state says itself in words (never colour
// alone), clashes name their files, and the edits note shows only while an
// update would commit them.
import { expect, it } from "vitest";
import { parseUpdates } from "../../../../src/api";
import { savesEditsNote, updateLook } from "../../../../src/settings/sections/advanced/updates";

const status = (fields: Record<string, unknown>) => parseUpdates({ state: "unknown", ...fields });

it.each<[string, Record<string, unknown>, string]>([
  ["available", { state: "available", behind: 5 }, "Update available · 5 new commits"],
  ["one commit", { state: "available", behind: 1 }, "Update available · 1 new commit"],
  [
    "clash",
    { state: "needs_claude", conflicts: ["a.toml", "b.py"] },
    "Needs Claude · 2 files clash: a.toml, b.py",
  ],
  [
    "many clashes",
    { state: "needs_claude", conflicts: ["a", "b", "c", "d"] },
    "Needs Claude · 4 files clash: a, b, c, …",
  ],
  ["error", { state: "error", message: "not a git clone" }, "Can't check · not a git clone"],
  ["unknown", {}, "Not checked yet"],
])("words the %s state", (_name, fields, words) => {
  expect(updateLook(status(fields)).words).toBe(words);
});

it("notes the commit of local edits only for a dirty tree with an update waiting", () => {
  expect(savesEditsNote(status({ state: "available", dirty: true }))).toMatch(/saved in a commit/);
  expect(savesEditsNote(status({ state: "available", dirty: false }))).toBeNull();
  expect(savesEditsNote(status({ state: "up_to_date", dirty: true }))).toBeNull();
});
