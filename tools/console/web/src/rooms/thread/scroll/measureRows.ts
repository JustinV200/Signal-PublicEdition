// What a look reads from the log: how far it scrolls, where each message is, and what is
// unfolded. Every message element carries `data-hash`.

/** A message and its place in the content: its top, however far the log is scrolled. */
export interface RowPlace {
  hash: string;
  at: number;
}

/** The furthest the log scrolls. */
export const endOf = (log: HTMLElement): number => log.scrollHeight - log.clientHeight;

/** What is unfolded in the log. What only opens a popover (`aria-haspopup`) doesn't count. */
export function openIn(log: HTMLElement): ReadonlySet<Element> {
  return new Set(log.querySelectorAll('[aria-expanded="true"]:not([aria-haspopup])'));
}

const rowsOf = (log: HTMLElement) => Array.from(log.querySelectorAll<HTMLElement>("[data-hash]"));

const placeIn = (log: HTMLElement, row: HTMLElement) =>
  row.getBoundingClientRect().top - log.getBoundingClientRect().top + log.scrollTop;

/**
 * The first message in view and every one after it. Should the first be withdrawn or cleared,
 * the next survivor keeps its own place.
 */
export function rowsFromView(log: HTMLElement): RowPlace[] {
  const top = log.getBoundingClientRect().top;
  return rowsOf(log)
    .filter((row) => row.getBoundingClientRect().bottom > top)
    .map((row) => ({ hash: row.dataset.hash ?? "", at: placeIn(log, row) }));
}

/** The message's place, or null when it has no row. Compared as text, never as a selector. */
export function placeOf(log: HTMLElement, hash: string): number | null {
  const row = rowsOf(log).find((one) => one.dataset.hash === hash);
  return row ? placeIn(log, row) : null;
}
