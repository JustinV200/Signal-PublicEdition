// A word the skills models share: how a short list reads in a sentence.

/** `a`, `a and b`, `a, b and c`; "" for none. */
export function listWords(items: readonly string[]): string {
  if (items.length <= 1) return items[0] ?? "";
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}
