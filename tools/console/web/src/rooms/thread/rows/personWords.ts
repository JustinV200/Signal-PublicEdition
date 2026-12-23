// A member as plain words for a label or a spoken line, where `SaidName` can't be drawn.
import type { NamedKey } from "../../../api/rooms";
import { keyedName } from "../../words/roomWords";

/** Key, then the cleaned name. A missing key is said, not skipped. */
export function personWords(who: Pick<NamedKey, "name" | "keyShort">): string {
  const keyShort = who.keyShort || "key unknown";
  // With no name the daemon gives the short key: say it once.
  const name = who.name && who.name !== who.keyShort ? who.name : null;
  return keyedName({ name, keyShort });
}
