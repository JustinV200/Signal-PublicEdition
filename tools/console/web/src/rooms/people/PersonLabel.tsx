// Whether you know this key (spec 6.2): known, new to you, or a familiar name on a new key.
import type { Person } from "../../api/rooms";
import { StateTag } from "../../ui";
import { WarnText } from "../look/WarnText";
import { nameOf, plainName } from "../words/roomWords";

/** The daemon's label quotes a room's name; this is room enough for it. */
const LABEL_MAX = 160;

/** Nothing for yourself or an unlabelled person. */
export function PersonLabel({
  person,
}: {
  person: Pick<Person, "name" | "keyShort" | "label" | "labelText">;
}) {
  switch (person.label) {
    case "known":
      return (
        <StateTag shape="check" word={plainName(person.labelText || "known", LABEL_MAX)} wraps />
      );
    case "new":
      return <StateTag shape="half" word="new to you" />;
    case "different_key":
      return <WarnText>Not the {nameOf(person)} you know: different key</WarnText>;
    default:
      return null;
  }
}
