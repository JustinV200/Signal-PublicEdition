// People and the enums every other rooms parser shares.
import type { Dict } from "../../parseFields";
import type { NamedKey, Person, Role, RoomMode } from "../types";
import { maybe, oneOf, rows, text, textOrNull } from "./fields";

export const ROOM_MODES = ["full_trust", "secure", "read_only_agent", "chat_only"] as const;
export const ROLES = ["owner", "manager", "member"] as const;
const LABELS = ["you", "known", "different_key", "new"] as const;

/** An unknown mode reads as the least trusted one. */
export const mode = (value: unknown): RoomMode => oneOf(value, ROOM_MODES, "chat_only");
export const modeOrNull = (value: unknown): RoomMode | null =>
  value === null || value === undefined ? null : mode(value);
export const role = (value: unknown): Role | null => oneOf(value, ROLES, null);

export function namedKey(row: Dict): NamedKey | null {
  const key = text(row.key);
  if (!key) return null;
  return { key, name: text(row.name), keyShort: text(row.keyShort), keyFull: text(row.keyFull) };
}

export const namedKeys = (value: unknown): NamedKey[] => rows(value, namedKey);
export const maybeNamedKey = (value: unknown): NamedKey | null => maybe(value, namedKey);

export function person(row: Dict): Person | null {
  const key = text(row.key);
  if (!key) return null;
  return {
    key,
    keyShort: text(row.keyShort),
    keyFull: text(row.keyFull),
    name: textOrNull(row.name),
    role: role(row.role),
    label: oneOf(row.label, LABELS, null),
    labelText: text(row.labelText),
  };
}

export const people = (value: unknown): Person[] => rows(value, person);
export const maybePerson = (value: unknown): Person | null => maybe(value, person);
