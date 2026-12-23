// The words rooms screens say for modes, grants, powers and people (spec 1, 5), and the
// cleaning every untrusted name goes through before it is shown.
import type { Grant, Power, RoomMode } from "../../api/rooms";

export const MODE_NAMES: Record<RoomMode, string> = {
  full_trust: "Full trust",
  secure: "Secure",
  read_only_agent: "Read-only agent",
  chat_only: "Chat only",
};

export const MODE_LINES: Record<RoomMode, string> = {
  full_trust: "For people you trust and work with.",
  secure: "Shared agent that can use tools, but no shared files.",
  read_only_agent: "A shared assistant; nothing touches your computer.",
  chat_only: "Just talk.",
};

/** The modes, most trusting first. */
export const MODES: readonly RoomMode[] = ["full_trust", "secure", "read_only_agent", "chat_only"];

export const GRANT_WORDS: Record<Grant, string> = {
  invite: "can invite",
  approve_joins: "can approve joins",
  settings: "can change settings",
  shared_files: "can manage shared files",
};

export const POWER_WORDS: Record<Power, string> = {
  invite: "invite",
  shared_files: "shared files",
  clear: "Clear",
};

export const NOT_BUILT_WORDS = "Not available yet";
/** Goes by the error's text, though a failed part may also carry a `code` (Amendment 54): the
 * words must equal NOT_BUILT_WORDS in src/signal_console/rooms/errors/model.py. */
export const isNotBuilt = (error: string): boolean => error === NOT_BUILT_WORDS;
export const FULL_AUTO_WORDS = "room full auto is on for this PC";
/** A row whose votes, shares or full auto couldn't be read (contract Amendment 15). */
export const UNCHECKED_WORDS = "? couldn't check everything";

const NAME_MAX = 64;
const NO_NAME = "(no name)";
/** Characters that draw nothing: bidi controls, joiners, variation selectors and fillers. */
const INVISIBLE = /\p{Default_Ignorable_Code_Point}/gu;
/** Control characters, tabs, line breaks and the blank braille cell: a space each. */
const BLANKS = /[\p{Cc}\u2028\u2029\u2800]/gu;
/**
 * What a name may hold. Everything else is dropped, so a name can't draw the console's own marks
 * (`■`, `◆`, `·`, …) or other symbols. Emoji go too. Letters and numbers pass, so a few that
 * only resemble a mark (`〇`, `ᐅ`, `ㅇ`) still can.
 */
const NOT_ALLOWED = /[^\p{L}\p{M}\p{N}\s'’\-–.,:&()/_+#!?@“”]/gu;
/** Numbers in circles, and two letters that are a middle dot to the eye. */
const DOTS = /[\u2460-\u24FF\u2776-\u2793\u318D\uA78F]/gu;
/** A name can't start like a state line (`! …`, `? …`, `@ …`) or with a loose accent. */
const LEADING = /^[\s\p{M}!?@#:.,\-–/+]+/u;

/**
 * Untrusted text shown as a name (a person, room, device or label) as one safe line of at most
 * `max` characters, `…` marking a cut. Not for paths, messages or codes.
 */
export function plainName(name: string, max = NAME_MAX): string {
  const clean = name
    .replace(BLANKS, " ")
    .replace(INVISIBLE, "")
    .replace(NOT_ALLOWED, "")
    .replace(DOTS, "")
    .replace(LEADING, "")
    .replace(/\s+/g, " ")
    .trim();
  // By code point, so a cut never splits a surrogate pair.
  const characters = [...clean];
  if (characters.length > max) return `${characters.slice(0, max - 1).join("")}…`;
  return clean || NO_NAME;
}

/** What to call a person: their cleaned name, or their short key when they gave none. */
export function nameOf(person: { name: string | null; keyShort: string }): string {
  return person.name ? plainName(person.name) : person.keyShort;
}

/**
 * The key, then the name, for a plain string (a title, an `aria-label`) that names a person no
 * member list is beside. The isolates keep a right-to-left name from moving the key.
 */
export function keyedName(person: { name: string | null; keyShort: string }): string {
  if (!person.name) return person.keyShort;
  return `${person.keyShort} \u2068${plainName(person.name)}\u2069`;
}

/** "Sam", "Sam and Jo", "Sam, Jo and Ali". */
export function listNames(names: readonly string[]): string {
  if (names.length < 2) return names[0] ?? "";
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}
