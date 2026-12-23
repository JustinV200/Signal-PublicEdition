// Publishes the chat strip's live height as `--dock-lift` on the root element, so
// the question dock (questions.module.css) stands above the strip and never covers
// Send. The strip grows when Main's reply opens, so this follows it. Used by the frame.
import { useLayoutEffect } from "react";
import type { RefObject } from "react";

const LIFT_VAR = "--dock-lift";

/** Keeps `--dock-lift` equal to the height of `strip` while the caller is mounted. */
export function useStripHeight(strip: RefObject<HTMLElement | null>): void {
  useLayoutEffect(() => {
    const element = strip.current;
    if (!element) return;
    const root = document.documentElement;
    const publish = () => root.style.setProperty(LIFT_VAR, `${element.offsetHeight}px`);
    publish();
    const observer = new ResizeObserver(publish);
    observer.observe(element);
    return () => {
      observer.disconnect();
      root.style.removeProperty(LIFT_VAR);
    };
  }, [strip]);
}
