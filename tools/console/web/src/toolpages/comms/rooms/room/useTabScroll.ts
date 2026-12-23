// The tab row's scrolling when stacked: the open tab is kept in view, and it says whether
// more tabs sit past its end.
import { useEffect, useState } from "react";
import type { RefObject } from "react";

export function useTabScroll(
  listRef: RefObject<HTMLDivElement | null>,
  isStacked: boolean,
  open: string,
): boolean {
  const [hasMore, setHasMore] = useState(false);

  // One scrolling line when stacked: the open tab must not be off its end.
  useEffect(() => {
    if (!isStacked) return;
    const tab = listRef.current?.querySelector('[aria-selected="true"]');
    tab?.scrollIntoView({ inline: "nearest", block: "nearest" });
  }, [listRef, isStacked, open]);

  // Every render: a tab's words can widen the row without resizing it.
  useEffect(() => {
    const list = listRef.current;
    if (!list) return;
    const check = () => setHasMore(list.scrollLeft + list.clientWidth < list.scrollWidth - 1);
    check();
    list.addEventListener("scroll", check, { passive: true });
    const observer = new ResizeObserver(check);
    observer.observe(list);
    return () => {
      list.removeEventListener("scroll", check);
      observer.disconnect();
    };
  });

  return hasMore;
}
