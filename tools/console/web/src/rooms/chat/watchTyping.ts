// Who is typing in one room, from the live events. No React. Part of rooms/chat.
import { subscribeRoomEvents, subscribeRoomResync } from "../../api/rooms";
import type { NamedKey } from "../../api/rooms";
import { typingToSay } from "./typingWords";

export interface Typing {
  /** Without you. */
  people: readonly NamedKey[];
  /** For the status; "" when there is nothing new to say. */
  said: string;
}

export const NOBODY: Typing = { people: [], said: "" };

/**
 * Tells `listener` who is typing in `room` each time it is said, and nobody after a resync, when
 * what was missed can't be known. `saidAt` is kept by the caller, so the 10 s rule outlasts a
 * pause in watching.
 *
 * Returns the function that stops watching.
 */
export function watchTyping(
  at: { room: string; you: string },
  saidAt: Map<string, number>,
  listener: (typing: Typing) => void,
): () => void {
  const stopEvents = subscribeRoomEvents((event) => {
    if (event.type !== "room.typing" || event.data.room !== at.room) return;
    const people = event.data.people.filter((who) => who.key !== at.you);
    const now = performance.now();
    const said = typingToSay(people, saidAt, now);
    if (said) people.forEach((who) => saidAt.set(who.key, now));
    listener({ people, said });
  });
  const stopResync = subscribeRoomResync(() => listener(NOBODY));
  return () => {
    stopEvents();
    stopResync();
  };
}
