// The join code as it is typed: upper case, Crockford look-alikes read as digits, and the dash
// typed for you (spec 6.1). Pure.

const LOOK_ALIKES: Record<string, string> = { O: "0", I: "1", L: "1" };
const BEFORE_DASH = 5;
const CODE_CHARS = 11;
/** The finished code, dash included. */
export const CODE_LENGTH = CODE_CHARS + 1;

const charsOf = (text: string) => text.toUpperCase().replace(/[^A-Z0-9]/g, "");

export function codeDraft(text: string): string {
  const chars = charsOf(text)
    .replace(/[OIL]/g, (letter) => LOOK_ALIKES[letter] ?? letter)
    .slice(0, CODE_CHARS);
  if (chars.length <= BEFORE_DASH) return chars;
  return `${chars.slice(0, BEFORE_DASH)}-${chars.slice(BEFORE_DASH)}`;
}

/** Where the caret goes in the draft: after as many code characters as before it in `raw`. */
export function caretAfter(raw: string, caret: number): number {
  const count = Math.min(charsOf(raw.slice(0, caret)).length, CODE_CHARS);
  return count > BEFORE_DASH ? count + 1 : count;
}
