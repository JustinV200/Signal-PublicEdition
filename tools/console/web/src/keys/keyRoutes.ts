// The key decision the new shell's Home and ChatBox route, kept free of the DOM
// so it can be tested: which typed keys belong to the Home composer.

/** The parts of a KeyboardEvent the routing reads. */
export interface KeyInfo {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
}

// Focused fields that take typed letters themselves (a select's type-ahead picks an option).
const TEXT_FIELD_TAGS: ReadonlySet<string> = new Set(["TEXTAREA", "SELECT"]);
// The input types that take typed text; a checkbox or radio takes none, so letters go on to the composer.
const TEXT_INPUT_TYPES: ReadonlySet<string> = new Set([
  "",
  "text",
  "search",
  "email",
  "url",
  "tel",
  "password",
  "number",
]);
// Space presses a focused button or tab, so it stays with that control.
const SPACE = " ";

/** True for a key that types one character, with no Ctrl, Meta or Alt held. */
function isPrintable(key: KeyInfo): boolean {
  return key.key.length === 1 && !key.ctrlKey && !key.metaKey && !key.altKey;
}

/**
 * Whether a typed key goes to the composer: any printable key but Space,
 * unless focus is in a field that takes text itself (a text-like input, a
 * textarea or a select; a checkbox or radio doesn't count).
 *
 * @param key The key pressed.
 * @param focusedTag The focused element's tagName (`BODY` when nothing has focus).
 * @param inputType The focused INPUT's `type` (ignored for other tags; none counts as text).
 * @returns True when the shell should focus the input so the key lands there.
 */
export function sendsToInput(
  key: KeyInfo,
  focusedTag: string | undefined,
  inputType?: string,
): boolean {
  return isPrintable(key) && key.key !== SPACE && !isTextField(focusedTag, inputType);
}

/** Whether the focused element takes typed letters itself. */
function isTextField(tag: string | undefined, inputType: string | undefined): boolean {
  if (tag === "INPUT") return TEXT_INPUT_TYPES.has((inputType ?? "").toLowerCase());
  return TEXT_FIELD_TAGS.has(tag ?? "");
}
