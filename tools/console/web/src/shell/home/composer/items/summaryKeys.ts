// Which Skills rows have their explanation open: a set of row keys, changed by pure moves.

/**
 * A new set with `key` added or removed.
 * @param open The keys open now.
 * @param key The row to change.
 * @param want True forces it open, false forces it closed; omitted flips it.
 */
export function toggleKey(
  open: ReadonlySet<string>,
  key: string,
  want?: boolean,
): ReadonlySet<string> {
  const next = new Set(open);
  if (want ?? !open.has(key)) next.add(key);
  else next.delete(key);
  return next;
}
