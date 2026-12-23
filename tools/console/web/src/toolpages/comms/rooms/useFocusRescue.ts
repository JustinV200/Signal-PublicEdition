// The one rule for focus that has left the page: when the focused thing inside `rootRef` is
// removed (a row that vanished, a button that went with its block), `rescue` puts focus back.
// It watches the DOM, so it also sees what a child redraws on its own.
import { useEffect, useLayoutEffect, useRef } from "react";
import type { RefObject } from "react";

export function useFocusRescue(rootRef: RefObject<HTMLElement | null>, rescue: () => void) {
  const latest = useRef(rescue);
  useLayoutEffect(() => {
    latest.current = rescue;
  });

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    // The last focused thing inside the root; null once the owner is elsewhere.
    let held = root.contains(document.activeElement) ? document.activeElement : null;
    const note = ({ target }: FocusEvent) => {
      held = target instanceof Element && root.contains(target) ? target : null;
    };
    // A click on plain text leaves focus on nothing: what was focused before is done with.
    const drop = ({ target }: PointerEvent) => {
      const active = document.activeElement;
      if (active === document.body || !active?.contains(target as Node)) held = null;
    };
    const observer = new MutationObserver(() => {
      if (!held || held.isConnected) return;
      held = null;
      const active = document.activeElement;
      if (!active || active === document.body) latest.current();
    });
    observer.observe(root, { childList: true, subtree: true });
    document.addEventListener("focusin", note);
    document.addEventListener("pointerdown", drop, true);
    return () => {
      observer.disconnect();
      document.removeEventListener("focusin", note);
      document.removeEventListener("pointerdown", drop, true);
    };
  }, [rootRef]);
}
