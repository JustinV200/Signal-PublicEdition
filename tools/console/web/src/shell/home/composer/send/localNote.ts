// A local Note row: the page's own line in a log (a command's readout or the
// "sent to Main" line). It goes through the reducer as a `note` event, so it
// shows like the server's notes; it never reaches the server.
import type { StoreAction } from "../../../../state";

let noteCount = 0;

/** The action that adds a Note with `text` to `agent`'s log (main's when null). */
export function localNote(text: string, agent: string | null, now: number): StoreAction {
  noteCount += 1;
  const data = { id: `note-local-${now}-${noteCount}`, text, at: now };
  return {
    type: "server",
    event: { type: "note", data: agent ? { ...data, agent } : data },
    now,
  };
}
