// Keeps a tab that follows its end (Chat, Voice) at that end when the scroller changes height:
// the keyboard opening resizes the page, which would otherwise cover the newest lines.
import { useEffect } from "react";
import type { RefObject } from "react";

/** Counts as at the end within this many pixels. */
const SLACK = 40;

/** Puts `box` back at its end if it was there when it was `before` pixels tall. */
export function keepEnd(
  box: { scrollTop: number; readonly scrollHeight: number },
  before: number,
): void {
  if (box.scrollHeight - box.scrollTop - before <= SLACK) box.scrollTop = box.scrollHeight;
}

/** `keepEnd` on every change of `ref`'s height, while `isFollowing`. */
export function useKeepEnd(ref: RefObject<HTMLElement | null>, isFollowing: boolean): void {
  useEffect(() => {
    const box = ref.current;
    if (!box || !isFollowing || typeof ResizeObserver === "undefined") return;
    let height = box.clientHeight;
    const watch = new ResizeObserver(() => {
      keepEnd(box, height);
      height = box.clientHeight;
    });
    watch.observe(box);
    return () => watch.disconnect();
  }, [ref, isFollowing]);
}
