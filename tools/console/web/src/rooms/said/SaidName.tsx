// A member as every U42 line shows them: the key, then the name, in one box that never breaks
// between them, so nothing a name holds can come first. Part of rooms/said.
import type { NamedKey } from "../../api/rooms";
import { PersonName } from "../people/PersonName";
import { plainName } from "../words/roomWords";
import styles from "./said.module.css";

/** Key, then name. The only way U42 shows a member. */
export function SaidName({ who }: { who: NamedKey }) {
  // Someone who gave no name comes with their short key as one: show it once.
  const hasName = who.name !== "" && plainName(who.name, Infinity) !== who.keyShort;
  return (
    <span className={styles.who}>
      <code title={who.keyFull || undefined}>{who.keyShort || "key unknown"}</code>
      {hasName && <PersonName person={who} />}
    </span>
  );
}
