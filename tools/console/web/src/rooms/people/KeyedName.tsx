// A person named where no member list shows their key: two people can choose one name, so the
// short key stands directly before it, in one box that doesn't break.
import type { Person } from "../../api/rooms";
import { PersonName } from "./PersonName";
import styles from "./people.module.css";

/** `5B0D E4A8 Sam Reyes`; the key alone when they gave no name. */
export function KeyedName({ person }: { person: Pick<Person, "name" | "keyShort" | "keyFull"> }) {
  return (
    <span className={styles.keyed}>
      <code title={person.keyFull}>{person.keyShort}</code>
      {person.name && (
        <>
          {" "}
          <PersonName person={person} />
        </>
      )}
    </span>
  );
}
