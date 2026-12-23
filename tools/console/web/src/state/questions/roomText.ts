// How a room's text is drawn, in the dialog and in the Note: others wrote it, so
// nothing in it may hide, collapse or pass for another line.
import { visiblePath, visibleText } from "../../ui";

/** The start of a `<U+XXXX>` mark that a cut left unfinished. */
const CUT_MARK = /<(?:U(?:\+[0-9A-F]*(?: [a-z ]*)?)?)?$/;

/**
 * `text` with hidden characters, line ends and collapsing spaces spelled out, then cut to
 * `max` drawn characters with `…`. Marked first, so a cut never leaves half an emoji.
 * For drawing only: answers and keys use the original.
 */
export function roomText(text: string, max = Infinity): string {
  const marked = visiblePath(text);
  const { shown, to } = visibleText(marked, { budget: max });
  return to < marked.length ? `${shown.replace(CUT_MARK, "")}…` : shown;
}
