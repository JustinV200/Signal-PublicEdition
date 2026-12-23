// A JSON array read as strings: anything that isn't a string is dropped, a non-array is empty.

/** The string items of `value`. */
export function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}
