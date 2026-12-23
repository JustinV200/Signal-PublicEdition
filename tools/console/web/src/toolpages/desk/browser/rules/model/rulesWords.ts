// The Browser rules' headline words, pure: what the browser can open, from the rules in force.
import type { Rules } from "./rulesModel";

/** The headline's lead; the summary line drops it. */
export const HEADLINE_LEAD = "Browser can open: ";

/** True when nothing can be opened: the allow list is empty and All sites is off. */
export function isBlockingEverything(rules: Rules): boolean {
  return !rules.isAllowAll && rules.allow.length === 0;
}

/** `Browser can open: only 14 allowed sites`, `... every site except 2 blocked`, `... nothing yet`. */
export function headlineWords(rules: Rules): string {
  if (rules.isAllowAll) {
    const blocked = rules.deny.length > 0 ? ` except ${rules.deny.length} blocked` : "";
    return `${HEADLINE_LEAD}every site${blocked}`;
  }
  if (isBlockingEverything(rules)) return `${HEADLINE_LEAD}nothing yet`;
  const count = rules.allow.length;
  return `${HEADLINE_LEAD}only ${count} allowed site${count === 1 ? "" : "s"}`;
}
