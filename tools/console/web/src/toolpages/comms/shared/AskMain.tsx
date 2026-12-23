// The `Ask Main` button of the comms rows: puts the starter text in the page's chat box
// and focuses it (the frame's `askMain`). Nothing is sent from here.
import { Button } from "../../../ui";
import type { ListState } from "../../frame";

/** Prefills the chat box with `text` on click. */
export function AskMain({ text, state }: { text: string; state: ListState }) {
  return <Button onClick={() => state.askMain(text)}>Ask Main</Button>;
}
