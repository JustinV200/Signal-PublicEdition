// The rule both chat boxes (a tool page's and the phone's) share for a prefilled
// starter such as `About analysis run 12: `: a draft holding only the starter has no
// question yet, so it is sent like an empty one would be: not at all.

/** Words shown beside Send while the box holds only the starter. */
export const STARTER_ONLY_REASON = "type your question after the colon";

/**
 * @param draft The box's text.
 * @param starter The text a fill put in the box, or null when none did.
 * @returns True when the draft is just that starter, ignoring outer spaces.
 */
export function isStarterOnly(draft: string, starter: string | null): boolean {
  return starter !== null && draft.trim() === starter.trim();
}
