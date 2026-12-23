// What a thread's panel shows while the room list may still be old: a thread opened on an old
// unread count would open in the wrong place and mark what was never read.
import { look } from "../../../../rooms";
import { Mark } from "../../../../ui";

/** `Reading chat…`, as the thread's own loading line; `what` is the words after `Reading`. */
export function ListReading({ what }: { what: string }) {
  return (
    <p className={look.line} role="status">
      <Mark shape="dashedRing" /> Reading {what}…
    </p>
  );
}
