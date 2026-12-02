// The status line's `↑ Update` button, public edition only: shown while an
// update is available or needs Claude (state.updates, read by app's
// useUpdates; null in the private edition, so it never shows there). It opens
// System, where the Updates card has the button that does it.
import { useStore } from "../../state";
import { Button } from "../../ui";

/** The button, or nothing. */
export function UpdatePointer() {
  const { state, dispatch } = useStore();
  const status = state.updates?.state;
  if (status !== "available" && status !== "needs_claude") return null;
  return <Button onClick={() => dispatch({ type: "view", view: "system" })}>↑ Update</Button>;
}
