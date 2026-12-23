// The status line's words as messages arrive. A live log would also read out earlier pages and
// your own words, so the log is silent and this says only what is new at its end.
import { useEffect, useRef, useState } from "react";
import type { RoomMessage } from "../../api/rooms";
import { announceWords } from "./announce";
import { addedRows } from "./scroll/decideScroll";

/** At most one announcement this often; what comes between is said together. */
const GAP_MS = 3000;

/** Your agent's replies and questions are news to you; what you wrote or pressed isn't. */
const isNews = (message: RoomMessage) =>
  !message.mine || message.kind === "reply" || message.kind === "question";

/** The words to put in a `role="status"`, for the messages of an open thread. */
export function useAnnounce(messages: readonly RoomMessage[] | null): string {
  const [said, setSaid] = useState("");
  const held = useRef<ReadonlySet<string> | null>(null);
  const waiting = useRef<RoomMessage[]>([]);
  const saidAt = useRef(-Infinity);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    if (!messages) return;
    // The first read is what was there already.
    if (held.current) waiting.current.push(...addedRows(held.current, messages).filter(isNews));
    held.current = new Set(messages.map((one) => one.hash));
    if (waiting.current.length === 0 || timer.current !== undefined) return;
    const wait = Math.max(0, saidAt.current + GAP_MS - performance.now());
    timer.current = setTimeout(() => {
      timer.current = undefined;
      saidAt.current = performance.now();
      setSaid(announceWords(waiting.current));
      waiting.current = [];
    }, wait);
  }, [messages]);

  useEffect(
    () => () => {
      clearTimeout(timer.current);
      timer.current = undefined;
    },
    [],
  );

  return said;
}
