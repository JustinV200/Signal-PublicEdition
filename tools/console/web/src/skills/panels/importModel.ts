// The Import panel's pure words and rules (ds2 3.1, 3.2): hints, the rename check, and what
// a name clash says. The server decides whether Replace is allowed (`canReplace`); the
// catalog only tells which kind of skill holds the name, for the words.
import type { CatalogSkill, Clash } from "../../api";
import { sourceLook } from "../sourceLook";

export type ImportKind = "folder" | "git";

const NAME_RULE = /^[a-z0-9-]{1,64}$/;
const NAME_RULE_WORDS = "Names use a-z, 0-9 and - (1 to 64 characters).";

/** `""` when `name` is a valid skill name, else the words that say why not. */
export function renameProblem(name: string): string {
  return NAME_RULE.test(name) ? "" : `"${name}" isn't a valid name. ${NAME_RULE_WORDS}`;
}

/** The line under the field. */
export function importHint(kind: ImportKind): string {
  return kind === "folder"
    ? "The folder is copied, hashed and held outside every agent's skills path until you approve it. Symlinks and hardlinks are refused; the cap is 5 MB."
    : "The repo is cloned over https, hashed and held outside every agent's skills path until you approve it. Only https:// URLs; links are refused; the cap is 5 MB.";
}

/** The field's placeholder. */
export function importPlaceholder(kind: ImportKind): string {
  return kind === "folder" ? "C:\\path\\to\\skill" : "https://…";
}

/** What the title says while the server works. */
export function workingWords(kind: ImportKind): string {
  return kind === "folder" ? "copying…" : "cloning…";
}

/** What the user picked on a clash: a new name, or to replace. */
export type ClashPick = { kind: "rename"; name: string } | { kind: "replace" };

/** The primary button's label: `Review`, `Review as <name>` or `Review and replace`. */
export function reviewLabel(pick: ClashPick | null): string {
  if (pick?.kind === "rename") return `Review as ${pick.name}`;
  return pick ? "Review and replace" : "Review";
}

export interface ClashWords {
  headline: string;
  replaceLabel: string;
  /** Why Replace is off; "" when it is allowed. */
  replaceOff: string;
}

/**
 * The clash block's words: who holds the name, and whether Replace is on offer. `reason` is
 * the server's own words, shown when the catalog has no row to name (it should always have).
 */
export function clashWords(
  clash: Clash,
  catalog: readonly CatalogSkill[],
  reason = "",
): ClashWords {
  const { name } = clash;
  const holder = catalog.find((skill) => skill.name === name && skill.source !== "user");
  const isYours = catalog.some((skill) => skill.name === name && skill.source === "user");
  if (!clash.canReplace) {
    if (!holder) {
      return {
        headline: `! ${reason}`,
        replaceLabel: `Replace Yours: ${name}`,
        replaceOff: "That name can't be replaced from here: rename this one.",
      };
    }
    const who = sourceLook(holder.source).word;
    return {
      headline: `! Name taken: "${name}" is already a ${who} skill.`,
      replaceLabel: `Replace Yours: ${name}`,
      replaceOff: `A ${who} skill can't be replaced from here: rename this one.`,
    };
  }
  if (isYours) {
    return {
      headline: `! Name taken: "${name}" is already one of Yours.`,
      replaceLabel: `Replace Yours: ${name}`,
      replaceOff: "",
    };
  }
  return {
    headline: `! Name taken: "${name}" is already waiting under Not approved.`,
    replaceLabel: "Replace the waiting import",
    replaceOff: "",
  };
}
