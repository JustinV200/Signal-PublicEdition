// What Leave and End say. Pure.

export const KEEP_QUESTION = "Leave this room? You can only come back with a new invite or code.";

export const DELETE_WORDS =
  "Deletes your copy of the files on this PC, including changes that haven't synced yet. " +
  "This can't be undone. You can only come back with a new invite or code.";

export const OWNER_WORDS =
  "You're the owner, so you can't leave here. Handing the room over isn't available yet; " +
  "you can end it.";

/** For a room you're already out of. `folder` is null when it isn't known. */
export function goneWords(folder: string | null): { before: string; after: string } {
  const before = "You're already out of this room.";
  const after = "Taking this room off the list can't be done yet.";
  if (folder === null) return { before, after };
  return {
    // Leaving may have deleted it, and the room keeps its folder's path either way.
    before: `${before} If you kept your copy, it's in`,
    after: `Delete it there yourself if you don't want it. ${after}`,
  };
}
