// Tells the room you are typing, sparingly: true at most every 2 s, false once when you stop
// or leave.
import { useEffect, useMemo } from "react";
import { setTyping } from "../../../api/rooms";

const RESEND_MS = 2_000;

/** The sending rule for one room, outside React so it can keep its own time. */
function createTypingSender(room: string) {
  let sentAt: number | null = null;
  // A lost typing flag is harmless, so failures are ignored.
  const send = (typing: boolean) => void setTyping(room, typing).catch(() => {});
  return {
    typed() {
      const now = Date.now();
      if (sentAt !== null && now - sentAt < RESEND_MS) return;
      sentAt = now;
      send(true);
    },
    stopped() {
      if (sentAt === null) return;
      sentAt = null;
      send(false);
    },
  };
}

/** `typed` on each keystroke; `stopped` on send or blur (also done on unmount). */
export function useTypingSender(room: string): { typed(): void; stopped(): void } {
  const sender = useMemo(() => createTypingSender(room), [room]);
  useEffect(() => () => sender.stopped(), [sender]);
  return sender;
}
