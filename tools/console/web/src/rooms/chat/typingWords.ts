// The words of the typing line: the count first, then up to two people, key before name. Pure.
// Part of rooms/chat.
import type { NamedKey } from "../../api/rooms";
import { keyedName } from "../words/roomWords";

/** Past this many, only the count: no list is short enough to read. */
export const NAMED_MAX = 2;
/** The status says a person again only after this long. */
const SAY_AGAIN_MS = 10_000;

/** `2 typing`: always first, so nothing a name holds can change how many it says. */
export const typingCount = (count: number): string => `${count} typing`;

/** A person in a plain string, key first. */
const keyFirst = (who: NamedKey): string =>
  keyedName({ name: who.name, keyShort: who.keyShort || "key unknown" });

/**
 * The sentence for the status, or "" when there is nothing new to say: nobody is typing, or
 * everyone who is was said within the last 10 s. `saidAt` holds when each key was last said, by
 * the same clock as `now`; the caller records it.
 */
export function typingToSay(
  people: readonly NamedKey[],
  saidAt: ReadonlyMap<string, number>,
  now: number,
): string {
  const isNews = people.some((who) => now - (saidAt.get(who.key) ?? -Infinity) >= SAY_AGAIN_MS);
  if (!isNews) return "";
  const names = people.length > NAMED_MAX ? "" : `: ${people.map(keyFirst).join(", ")}`;
  return `${typingCount(people.length)}${names}`;
}
