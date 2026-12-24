// Shape checks on the named managers list. A bad row fails the whole read: a list with a
// manager silently missing would look like it was deleted.
import { isDict, stringOr } from "../parseFields";
import type { NamedManager, NamedManagerList } from "./types";

const BAD_LIST = "the list of named managers came back in a shape this page doesn't know";

/** One manager. Throws on a shape it doesn't know. */
export function parseManager(value: unknown): NamedManager {
  if (!isDict(value) || typeof value.id !== "string" || typeof value.name !== "string")
    throw new Error(BAD_LIST);
  return {
    id: value.id,
    name: value.name,
    model: stringOr(value.model, null),
    repo: stringOr(value.repo, null),
    instructions: stringOr(value.instructions, ""),
  };
}

/** `GET /api/named-managers`. Throws on a shape it doesn't know. */
export function parseNamedManagers(value: unknown): NamedManagerList {
  if (!isDict(value) || !Array.isArray(value.managers)) throw new Error(BAD_LIST);
  return {
    managers: value.managers.map(parseManager),
    isUnreadable: value.isUnreadable === true,
    hasLastGood: value.hasLastGood === true,
  };
}
