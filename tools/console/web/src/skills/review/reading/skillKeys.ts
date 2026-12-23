// The one rule about SKILL.md's settings block: the page shows every top-level key exactly as
// written, or it says why it can't and Approve is off. No list of keys decides what is shown,
// and anything that two readers could split differently counts as unreadable.

export const MAX_KEYS = 20;
export const MAX_KEY_CHARS = 64;

/** One top-level key and the line of SKILL.md it is on. */
export interface SkillKey {
  key: string;
  line: number;
}

/** Every top-level key of SKILL.md, or why the page can't show them all. */
export type SkillKeys =
  | { kind: "shown"; keys: SkillKey[] }
  /** `why` is the banner; `off` is the reason beside Approve. */
  | { kind: "blocked"; why: string; off: string };

const CANT_APPROVE = "This skill can't be approved here.";
const UNREADABLE = `SKILL.md's settings block can't be read for certain, so its keys can't be shown. ${CANT_APPROVE}`;
const TOO_LONG = `SKILL.md has a key longer than ${MAX_KEY_CHARS} characters, so its keys can't all be shown. ${CANT_APPROVE}`;
const REPEATED = `SKILL.md sets the same key twice, so its value isn't certain. ${CANT_APPROVE}`;
const tooMany = (count: number) =>
  `SKILL.md sets ${count.toLocaleString("en-US")} different keys, and at most ${MAX_KEYS} can be shown here. ${CANT_APPROVE} Its author can put extra data under one key, such as metadata.`;

const NOT_ALL_SHOWN = "SKILL.md's keys can't all be shown (see above).";
const SET_TWICE = "SKILL.md sets the same key twice (see above).";

const KEY = /^([A-Za-z][\w-]*):(?:[ \t]|$)/;
const EMPTY_VALUE = /^[^:]*:[ \t]*$/;
/** Characters some readers take for a line end. */
const ODD_BREAK = /[\r\v\f\x1c-\x1e\x85\u2028\u2029]/;
const DESCRIBING = new Set([
  "name",
  "description",
  "summary",
  "license",
  "compatibility",
  "metadata",
  "version",
]);

/**
 * Whether a list may start or go on: not at all, right after a key with no value, or already
 * inside one (where its items' own lines and blanks don't end it).
 */
type ListState = "none" | "may-start" | "in-list";

/** The keys of the lines between the fences; null when a line isn't one the page is sure of. */
function topKeys(block: string[]): SkillKey[] | null {
  const keys: SkillKey[] = [];
  let list: ListState = "none";
  for (const [index, line] of block.entries()) {
    if (ODD_BREAK.test(line)) return null;
    const key = KEY.exec(line)?.[1];
    if (key !== undefined) {
      keys.push({ key, line: index + 2 }); // the opening fence is line 1
      list = EMPTY_VALUE.test(line) ? "may-start" : "none";
    } else if (line === "-" || line.startsWith("- ")) {
      if (list === "none") return null;
      list = "in-list";
    } else if (!line.startsWith("#")) {
      const isBlank = !line.trim();
      if (!isBlank && (!keys.length || !line.startsWith(" "))) return null;
      if (list !== "in-list") list = "none";
    }
  }
  return keys;
}

/** The block between the fences; [] without one, null when it can't be told for certain. */
function blockOf(text: string): string[] | null {
  const plain = text.replace(/^\uFEFF+/, "");
  const [first, ...rest] = plain.split("\n").map((line) => line.replace(/\r$/, ""));
  if (first !== "---") return /^\s*---/.test(plain) ? null : [];
  const end = rest.findIndex((line) => line.includes("---"));
  return end >= 0 && rest[end] === "---" ? rest.slice(0, end) : null;
}

/** Why these keys can't all be shown; "" when they can. */
function refusal(keys: SkillKey[]): string {
  const different = new Set(keys.map(({ key }) => key));
  if (keys.some(({ key }) => key.length > MAX_KEY_CHARS)) return TOO_LONG;
  if (different.size > MAX_KEYS) return tooMany(different.size);
  return different.size < keys.length ? REPEATED : "";
}

/** Reads SKILL.md's whole text, so only while the review is read, never on a render. */
export function skillKeys(text: string | null): SkillKeys {
  const block = text === null ? null : blockOf(text);
  const keys = block && topKeys(block);
  if (!keys) return { kind: "blocked", why: UNREADABLE, off: NOT_ALL_SHOWN };
  const why = refusal(keys);
  if (!why) return { kind: "shown", keys };
  return { kind: "blocked", why, off: why === REPEATED ? SET_TWICE : NOT_ALL_SHOWN };
}

/** Whether every key only describes the skill. It changes the look, never what is shown. */
export function onlyDescribes(keys: readonly string[]): boolean {
  return keys.every((key) => DESCRIBING.has(key));
}
