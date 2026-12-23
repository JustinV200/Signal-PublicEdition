// Ticks in a list as a change, never the list as last read: two windows, or two saves in a
// row, then can't undo each other. Pure.

export interface ChangeSet {
  add: readonly string[];
  remove: readonly string[];
}

export const NO_CHANGE: ChangeSet = { add: [], remove: [] };

const without = (list: readonly string[], item: string) => list.filter((each) => each !== item);

/** The change after `item`'s box is clicked; `server` is the list as last read. */
export function toggled(change: ChangeSet, item: string, server: readonly string[]): ChangeSet {
  // Only what is still pending counts: an entry the server already has would eat the click.
  const left = settled(change, server);
  if (left.add.includes(item)) return { ...left, add: without(left.add, item) };
  if (left.remove.includes(item)) return { ...left, remove: without(left.remove, item) };
  return server.includes(item)
    ? { ...left, remove: [...left.remove, item] }
    : { ...left, add: [...left.add, item] };
}

/** Drops what the server already has: someone else did it, or your save arrived. */
export function settled(change: ChangeSet, server: readonly string[]): ChangeSet {
  return {
    add: change.add.filter((item) => !server.includes(item)),
    remove: change.remove.filter((item) => server.includes(item)),
  };
}

/** The ticks to draw: the server's list with your pending change on top. */
export function shownList(server: readonly string[], change: ChangeSet): string[] {
  const { add, remove } = settled(change, server);
  return [...server.filter((item) => !remove.includes(item)), ...add];
}
