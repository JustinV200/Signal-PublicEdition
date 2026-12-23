// The rooms parsers' own field checks, over parseFields.ts. Every value is untrusted: an
// unknown enum reads as the fallback the caller names (always the least-permissive one), a
// missing list is [], and a row without its id is dropped, never thrown. The exceptions are what
// "none" would read as good news (Amendment 15): `fullAuto` (row and head), `toVote`,
// `sharesWaiting`, the head's `requests` and the members part's `pending` read as
// null when missing or odd.
import { dictList, isDict, numberOrNull, stringOr } from "../../parseFields";
import type { Dict } from "../../parseFields";

export const text = (value: unknown): string => stringOr(value, "");
export const textOrNull = (value: unknown): string | null => stringOr(value, null);
export const count = (value: unknown): number => numberOrNull(value) ?? 0;
/** A count of things: a whole number from 0 up, else null. */
export const countOrNull = (value: unknown): number | null => {
  const found = numberOrNull(value);
  return found !== null && Number.isInteger(found) && found >= 0 ? found : null;
};
/** True only for a real `true`. */
export const flag = (value: unknown): boolean => value === true;
export const flagOrNull = (value: unknown): boolean | null =>
  typeof value === "boolean" ? value : null;
/** A dict, or {} so a missing block reads as its defaults. */
export const dict = (value: unknown): Dict => (isDict(value) ? value : {});

export function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
}

export function stringsOrNull(value: unknown): string[] | null {
  return Array.isArray(value) ? strings(value) : null;
}

/** `value` when it is one of `allowed`, else `fallback`. */
export function oneOf<const T extends string, F>(
  value: unknown,
  allowed: readonly T[],
  fallback: F,
): T | F {
  return allowed.find((item) => item === value) ?? fallback;
}

/** The known values in a list; unknown ones are dropped. */
export function known<T extends string>(value: unknown, allowed: readonly T[]): T[] {
  return strings(value).filter((v): v is T => allowed.includes(v as T));
}

/**
 * A part's `unchecked` list: the fields whose read failed. Every one of `names` when it is
 * missing or odd, since an empty value must then not read as "none".
 */
export function unchecked<const T extends string>(value: unknown, names: readonly T[]): T[] {
  return Array.isArray(value) && value.every((name) => names.includes(name as T))
    ? (value as T[])
    : [...names];
}

/** Each dict in `value` through `parse`; the ones it rejects are dropped. */
export function rows<T>(value: unknown, parse: (row: Dict) => T | null): T[] {
  return dictList(value)
    .map(parse)
    .filter((row): row is T => row !== null);
}

/**
 * `rows`, but null when the list couldn't be checked: not a list, or a list with nothing
 * readable in it. Never [] for either, which would read as "none".
 */
export function rowsOrNull<T>(value: unknown, parse: (row: Dict) => T | null): T[] | null {
  if (!Array.isArray(value)) return null;
  const parsed = rows(value, parse);
  return value.length > 0 && parsed.length === 0 ? null : parsed;
}

/** `parse` of a dict, else null. */
export function maybe<T>(value: unknown, parse: (row: Dict) => T | null): T | null {
  return isDict(value) ? parse(value) : null;
}

/**
 * A reply that must be there: `parse` of it.
 * @throws Error when it isn't an object or `parse` rejects it.
 */
export function required<T>(value: unknown, parse: (row: Dict) => T | null): T {
  const parsed = maybe(value, parse);
  if (parsed === null) throw new Error("the console sent a rooms reply it couldn't read");
  return parsed;
}
