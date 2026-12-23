// What a setting is known to be. A value that couldn't be read is never drawn as off or on.
import type { RoomsResult, SettingsPart } from "../../../../../api/rooms";
import type { PartView } from "../../../../../rooms";

export type Known<T> =
  | { kind: "reading" }
  | { kind: "known"; value: T }
  /** The daemon doesn't have it yet. */
  | { kind: "notBuilt" }
  /** The last read failed, or left this out: draw no value, switch or tick. */
  | { kind: "failed" };

/** A setting the page can name in `unchecked`, and reads null when the daemon hasn't got it. */
export type SettingField = SettingsPart["unchecked"][number];

/**
 * A whole part, or one value picked from it. A failed read is `failed` even with older data
 * beside it: what the room says now isn't known.
 */
export function knownPart<T>(view: PartView<T>): Known<T>;
export function knownPart<T, V>(view: PartView<T>, pick: (data: T) => V): Known<V>;
export function knownPart<T>(view: PartView<T>, pick: (data: T) => unknown = (data) => data) {
  if (view.error) return { kind: view.error.code === "not_built" ? "notBuilt" : "failed" };
  if (view.data === null) return { kind: "reading" };
  return { kind: "known", value: pick(view.data) };
}

/**
 * One of the settings that may be missing. Null and named in `unchecked` is `failed`; null
 * otherwise is `notBuilt`. For `payer`, `notBuilt` also means nobody has chosen one.
 */
export function knownOf<K extends SettingField>(
  view: PartView<SettingsPart>,
  field: K,
): Known<NonNullable<SettingsPart[K]>> {
  const part = knownPart(view);
  if (part.kind !== "known") return part;
  if (part.value.unchecked.includes(field)) return { kind: "failed" };
  const value = part.value[field];
  return value === null
    ? { kind: "notBuilt" }
    : { kind: "known", value: value as NonNullable<SettingsPart[K]> };
}

/** Whether the off button shows: always, unless a read says it is off or there's no such thing. */
export function mayBeOn<T>(known: Known<T>, isOff: (value: T) => boolean): boolean {
  if (known.kind === "known") return !isOff(known.value);
  return known.kind !== "notBuilt";
}

/** What `TakeBack` says after it worked: fixed words, or words from the reply. */
export type DoneWords = string | ((result: RoomsResult) => string);
