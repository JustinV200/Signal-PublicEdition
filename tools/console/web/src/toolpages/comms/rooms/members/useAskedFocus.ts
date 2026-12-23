// Takes the focus another screen asked for (`openRoom(…, { focus })`), once the element is there.
import { useEffect } from "react";
import type { RefObject } from "react";
import { takeFocus, useNav } from "../nav";

/** Focuses the first button inside `ref`, or `ref` itself. */
export function useAskedFocus(room: string, target: string, ref: RefObject<HTMLElement | null>) {
  const { focus } = useNav();
  useEffect(() => {
    const element = ref.current;
    if (focus?.target !== target || !element || !takeFocus(room, target)) return;
    (element.querySelector("button") ?? element).focus();
  }, [focus, room, target, ref]);
}
