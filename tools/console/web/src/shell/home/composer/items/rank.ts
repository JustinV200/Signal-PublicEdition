// How well a command or skill matches the text typed after `/` (ds2 4.2).

/** A description is searched only once this many characters are typed. */
const DESCRIPTION_MIN_CHARS = 3;
const WORD_SPLIT = /[^a-z0-9/-]+/;

/**
 * The rank of a row for the typed text: 0 name prefix, 1 inside the name,
 * 2 a description word starts with it (3+ characters only), null no match.
 * The empty query matches everything at 0.
 */
export function matchRank(name: string, description: string, query: string): 0 | 1 | 2 | null {
  const text = query.toLowerCase();
  const lower = name.toLowerCase();
  if (lower.startsWith(text)) return 0;
  if (lower.includes(text)) return 1;
  if (text.length < DESCRIPTION_MIN_CHARS) return null;
  const words = description.toLowerCase().split(WORD_SPLIT);
  return words.some((word) => word.startsWith(text)) ? 2 : null;
}
