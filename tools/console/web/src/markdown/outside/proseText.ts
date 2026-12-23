// Someone else's words as prose: hidden characters spelled out, but for what ordinary writing
// needs. Used for message text, and for every prose part of another member's markdown.
import { visibleText } from "../../ui";

/** Spaces that have width, so they hide nothing: French and CJK text and pasted prose use them. */
const WIDE_SPACE = /[\u00A0\u1680\u2000-\u200A\u202F\u205F\u3000]/g;
/**
 * A zero-width non-joiner between two Arabic-script letters, which Persian needs. Letters only:
 * Arabic has marks of its own, and splitting between them would restart `visibleText`'s count of
 * stacked marks, so a tower of any height would pass.
 */
const PERSIAN_JOIN = /(?<=(?=\p{L})\p{Script=Arabic}\p{M}*)\u200C(?=(?=\p{L})\p{Script=Arabic})/gu;
const NON_JOINER = "\u200C";

/** `text` for prose: visibleText, but a space with width is a plain space and Persian keeps its non-joiner. */
export function proseText(text: string): string {
  return text
    .replace(WIDE_SPACE, " ")
    .split(PERSIAN_JOIN)
    .map((piece) => visibleText(piece).shown)
    .join(NON_JOINER);
}
