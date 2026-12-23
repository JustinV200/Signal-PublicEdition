// Picks the key of the newest message sent from this page, for the reveal-on-send scroll.
import type { LocalMessage } from "../../state";

/**
 * The temp id of the newest message sent from here, or null when none was. A send has it from
 * the moment it is made (its `id`, with a local `origin`); once the server accepts it, `localId`
 * holds that same temp id, so the key stays put. Replayed and incoming rows have neither.
 */
export function newestSendKey(messages: readonly LocalMessage[]): string | null {
  for (let i = messages.length - 1; i >= 0; i--) {
    const { localId, origin, id } = messages[i];
    const key = localId ?? (origin ? id : null);
    if (key) return key;
  }
  return null;
}
