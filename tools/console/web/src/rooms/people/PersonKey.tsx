// A person's key, short on screen and whole in the tooltip (spec 1).
import type { Person } from "../../api/rooms";

/** `key` and the short form. */
export function PersonKey({ person }: { person: Pick<Person, "keyShort" | "keyFull"> }) {
  return (
    <span>
      key <code title={person.keyFull}>{person.keyShort}</code>
    </span>
  );
}
