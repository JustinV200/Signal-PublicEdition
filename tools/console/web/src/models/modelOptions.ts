// The option lists of a model dropdown: its labels (`Use the default`, `sonnet (recommended)`)
// and which options the ceiling hides. Pure.
import type { SelectOption } from "../ui";
import { isAboveCeiling } from "./modelTier";
import { MODEL_MEANINGS, USE_DEFAULT_LABEL } from "./modelWords";

/** Every alias a per-tool model setting offers (the same list setup's MODEL_CHOICES holds). */
export const MODEL_CHOICES: readonly string[] = Object.keys(MODEL_MEANINGS);
const RECOMMENDED_SUFFIX = " (recommended)";

/** One option's words: `default` reads `Use the default`; the recommended one says so. */
export function modelOptionLabel(value: string, recommended: string | null): string {
  const name = value === "default" ? USE_DEFAULT_LABEL : value;
  return value === recommended ? `${name}${RECOMMENDED_SUFFIX}` : name;
}

/** The options a ceiling leaves, and the names it hides (in list order). */
export function modelSelectOptions(
  choices: readonly string[],
  recommended: string | null,
  ceiling: string | null,
): { options: SelectOption[]; hidden: string[] } {
  const shown = choices.filter((value) => !isAboveCeiling(value, ceiling));
  return {
    options: shown.map((value) => ({ value, label: modelOptionLabel(value, recommended) })),
    hidden: choices.filter((value) => isAboveCeiling(value, ceiling)),
  };
}

/** The line under a list that lost options to the ceiling; "" when none were hidden. */
export function ceilingHiddenWords(ceiling: string | null, hidden: readonly string[]): string {
  if (ceiling === null || hidden.length === 0) return "";
  return `Models above ${ceiling} are hidden (the ceiling in Settings > Models).`;
}

/** After a saved value the ceiling hides: what a run really uses. */
export function aboveCeilingWords(ceiling: string | null): string {
  return `above the ceiling: runs use ${ceiling}`;
}
