// The words for the hidden status line that tells a screen reader how many steps arrived below
// the fold: at most one announcement per `ANNOUNCE_EVERY_MS`, so a busy subagent doesn't chatter.
import { useEffect, useRef, useState } from "react";
import { newStepsWords } from "./transcriptWords";

/** The least time between two announcements. */
export const ANNOUNCE_EVERY_MS = 10_000;

/** `3 new steps` while `count` (rows below the fold) is above 0, rate-limited; "" at 0. */
export function useNewStepsStatus(count: number): string {
  const [words, setWords] = useState("");
  const lastSaidAt = useRef(0);
  useEffect(() => {
    const wait = count === 0 ? 0 : Math.max(0, lastSaidAt.current + ANNOUNCE_EVERY_MS - Date.now());
    const timer = setTimeout(() => {
      if (count > 0) lastSaidAt.current = Date.now();
      setWords(count > 0 ? newStepsWords(count) : "");
    }, wait);
    return () => clearTimeout(timer);
  }, [count]);
  return words;
}
