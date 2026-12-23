// The Skills list's pure rules (ds2 2): which rows show under a search, in what order,
// the header's counts and each row's note. Nothing here touches the DOM.
import type { AgentTree } from "../../../../api";
import type { CatalogSkill, PendingImport } from "../../../../api";
import { listWords, sourceLook } from "../../../../skills";

/** A manager on this branch prefix is a Make one with Claude run (c05's scratch worktree). */
export const SCRATCH_BRANCH_PREFIX = "scratch/";
/** The path part of a Make one draft's source, which marks a pending row as made, not imported. */
const DRAFT_MARKER = ".signal-skill-draft";
/** The skill Make one with Claude needs installed. */
const SKILL_CREATOR = "skill-creator";
const INVALID_NAME_WORDS = "Names use a-z, 0-9 and - (1 to 64 characters).";
// Left out on both sides, so `im` finds `I'm` and `skill creator` finds `skill-creator`.
const IGNORED_MARKS = /['’"-]/g;
const NOT_APPROVED_WORDS = "not approved";

/** One Making row: a Make one with Claude run, read from the agent tree. */
export interface MakingRow {
  id: string;
  name: string;
  pct: number;
}

export interface SkillGroups {
  making: MakingRow[];
  pending: PendingImport[];
  skills: CatalogSkill[];
  /** A search is typed and nothing in any group matches it. */
  isNoMatch: boolean;
}

/** The Making rows: the tree's managers on a scratch branch. */
export function makingRows(tree: AgentTree | null): MakingRow[] {
  return (tree?.managers ?? [])
    .filter((node) => node.branch?.startsWith(SCRATCH_BRANCH_PREFIX))
    .map((node) => ({ id: node.id, name: node.name, pct: node.progressPct ?? 0 }));
}

/** True when a valid `skill-creator` is installed (Make one with Claude needs it). */
export function hasSkillCreator(catalog: readonly CatalogSkill[]): boolean {
  return catalog.some((skill) => skill.name === SKILL_CREATOR && skill.valid);
}

/** Where a waiting import came from, in words: `from folder C:\…`, `from git https://…`, or Make one. */
export function originWords(source: string): string {
  return source.includes(DRAFT_MARKER) ? "from Make one with Claude" : `from ${source}`;
}

function normalise(text: string): string {
  return text.toLowerCase().replace(IGNORED_MARKS, "");
}

/** True when `text` holds every word of `query` (any order, case ignored). A blank query matches. */
export function matchesSearch(text: string, query: string): boolean {
  const haystack = normalise(text);
  return normalise(query)
    .split(/\s+/)
    .filter(Boolean)
    .every((word) => haystack.includes(word));
}

/** The source a row shows: a tool's skill is Signal's own ("■ Signal"), though it lives in the user's folder. */
export function rowSource(skill: CatalogSkill): string {
  return skill.installedWith ? "repo" : skill.source;
}

/** `installed with <tool>` for a tool's skill; "" otherwise. */
export function installedWithWords(skill: CatalogSkill): string {
  return skill.installedWith ? `installed with ${skill.installedWith}` : "";
}

function skillText(skill: CatalogSkill): string {
  return `${skill.name} ${skill.description} ${sourceLook(rowSource(skill)).word} ${installedWithWords(skill)}`;
}

function pendingText(row: PendingImport): string {
  return `${row.name} ${NOT_APPROVED_WORDS} ${originWords(row.source)}`;
}

function makingText(row: MakingRow): string {
  return `${row.name} making ${NOT_APPROVED_WORDS} ${originWords(DRAFT_MARKER)}`;
}

/** The three groups a search leaves: Making and waiting imports first, then skills by name. */
export function skillGroups(input: {
  catalog: readonly CatalogSkill[];
  pending: readonly PendingImport[];
  making: readonly MakingRow[];
  query: string;
}): SkillGroups {
  const { query } = input;
  const making = input.making.filter((row) => matchesSearch(makingText(row), query));
  const pending = input.pending
    .filter((row) => matchesSearch(pendingText(row), query))
    .sort((a, b) => (b.importedAt ?? 0) - (a.importedAt ?? 0));
  const skills = input.catalog
    .filter((skill) => matchesSearch(skillText(skill), query))
    .sort(
      (a, b) =>
        a.name.localeCompare(b.name) ||
        sourceLook(rowSource(a)).word.localeCompare(sourceLook(rowSource(b)).word),
    );
  const isEmpty = !making.length && !pending.length && !skills.length;
  return { making, pending, skills, isNoMatch: isEmpty && query.trim() !== "" };
}

/** The `--fg-2` line under a row: why it is invalid, or which other skills share its name; "" for none. */
export function rowNote(skill: CatalogSkill, catalog: readonly CatalogSkill[]): string {
  if (!skill.valid) return skill.problem || INVALID_NAME_WORDS;
  if (skill.unique) return "";
  const others = catalog.filter((row) => row.name === skill.name && row.path !== skill.path);
  if (!others.length) return skill.problem;
  const words = listWords(others.map((row) => sourceLook(row.source).word));
  const [skillsWord, showWord] = others.length > 1 ? ["skills", "them all"] : ["skill", "both"];
  return `Same name as the ${words} ${skillsWord}. The picker and the / menu show ${showWord}, with their source.`;
}

/** The header's counts: `reading your skills…` first, then `3 skills · 1 not approved`. */
export function headerWords(input: {
  catalog: readonly CatalogSkill[] | null;
  pending: readonly PendingImport[] | null;
  making: readonly MakingRow[];
  isLoading: boolean;
}): string {
  if (input.isLoading && !input.catalog) return "reading your skills…";
  const count = input.catalog?.length ?? 0;
  const notApproved = (input.pending?.length ?? 0) + input.making.length;
  return `${count} ${count === 1 ? "skill" : "skills"} · ${notApproved} ${NOT_APPROVED_WORDS}`;
}
