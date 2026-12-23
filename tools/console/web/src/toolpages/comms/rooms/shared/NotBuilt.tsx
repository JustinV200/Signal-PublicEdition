// What a pane shows until its unit lands.
import { look, NOT_BUILT_WORDS } from "../../../../rooms";

export function NotBuilt() {
  return <p className={look.hint}>{NOT_BUILT_WORDS}</p>;
}
