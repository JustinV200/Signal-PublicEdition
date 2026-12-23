// The one way a person's name is shown: names are untrusted, so cleaned, isolated, text only.
import type { Person } from "../../api/rooms";
import { nameOf, plainName } from "../words/roomWords";
import styles from "./people.module.css";

/** The name (or short key), then ` (you)`. */
export function PersonName({
  person,
  isYou = false,
}: {
  person: Pick<Person, "name" | "keyShort">;
  isYou?: boolean;
}) {
  const full = person.name ? plainName(person.name, Infinity) : person.keyShort;
  return (
    <>
      <bdi className={styles.name} title={full}>
        {nameOf(person)}
      </bdi>
      {isYou && " (you)"}
    </>
  );
}
