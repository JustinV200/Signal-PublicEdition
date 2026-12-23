// The one way a room's name is shown: untrusted like a person's.
import { plainName } from "../words/roomWords";
import styles from "./people.module.css";

/** The cleaned name, isolated, with the full one as its tooltip. */
export function RoomName({ name }: { name: string }) {
  return (
    <bdi className={styles.name} title={plainName(name, Infinity)}>
      {plainName(name)}
    </bdi>
  );
}
