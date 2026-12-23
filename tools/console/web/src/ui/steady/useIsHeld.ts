// Whether a list (the agent tree, the room list) is "held": the pointer is over it or focus is
// inside it, and the owner did something there (moved the pointer, pressed a key) in the last
// 2 s. While held, rows keep their places (useSteadyOrder). It lets go when both pointer and
// focus have left, or after HOLD_IDLE_MS without activity, so an idle hover doesn't freeze
// the order forever.
import { useEffect, useState } from "react";
import type { RefObject } from "react";

/** How long a pointer or key can sit still inside the list before the order may change. */
export const HOLD_IDLE_MS = 2000;

/** True while the owner is using the list in `navRef`; the order of its rows stays put. */
export function useIsHeld(navRef: RefObject<HTMLElement | null>): boolean {
  const [isHeld, setIsHeld] = useState(false);

  useEffect(() => {
    const nav = navRef.current;
    if (!nav) return;
    let isHover = false;
    let isFocused = false;
    let idleTimer: ReturnType<typeof setTimeout> | undefined;

    const release = () => {
      clearTimeout(idleTimer);
      setIsHeld(false);
    };
    // Any activity inside holds, and restarts the idle countdown.
    const hold = () => {
      setIsHeld(true);
      clearTimeout(idleTimer);
      idleTimer = setTimeout(() => setIsHeld(false), HOLD_IDLE_MS);
    };
    const enter = () => {
      isHover = true;
      hold();
    };
    const leave = () => {
      isHover = false;
      if (!isFocused) release();
    };
    const focusIn = () => {
      isFocused = true;
      hold();
    };
    const focusOut = (event: FocusEvent) => {
      if (event.relatedTarget instanceof Node && nav.contains(event.relatedTarget)) return;
      isFocused = false;
      if (!isHover) release();
    };

    nav.addEventListener("pointerenter", enter);
    nav.addEventListener("pointermove", hold);
    nav.addEventListener("pointerleave", leave);
    nav.addEventListener("focusin", focusIn);
    nav.addEventListener("focusout", focusOut);
    nav.addEventListener("keydown", hold);
    return () => {
      clearTimeout(idleTimer);
      for (const [name, handler] of [
        ["pointerenter", enter],
        ["pointermove", hold],
        ["pointerleave", leave],
        ["focusin", focusIn],
        ["focusout", focusOut],
        ["keydown", hold],
      ] as const)
        nav.removeEventListener(name, handler as EventListener);
    };
  }, [navRef]);

  return isHeld;
}
