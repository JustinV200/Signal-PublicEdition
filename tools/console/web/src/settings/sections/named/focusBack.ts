// Where focus goes when the control that had it is gone or was off for a while. The hooks act
// only on lost focus, so they never take it from a field the owner has moved to.
import { useCallback, useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { isFocusLost } from "../../../ui";

/** The Add button's opener key; a row's Edit button has its manager's id. */
export const ADD = "new";
/** The list's own Check again. */
export const CHECK = "check";

/**
 * Focuses the button in `[data-opener=<key>]`, or Add when that row is gone, or the open form's
 * first field when Add isn't shown, or Check again when the list couldn't be read.
 */
export function focusOpener(root: HTMLElement | null, opener: string): void {
  const find = (selector: string) => root?.querySelector<HTMLElement>(selector);
  const target =
    find(`[data-opener="${opener}"] button`) ??
    find(`[data-opener="${ADD}"] button`) ??
    find("fieldset input") ??
    find(`[data-opener="${CHECK}"] button`);
  target?.focus();
}

/** Returns a call that does `focusOpener` after the next render, if focus is lost by then. */
export function useFocusBack(root: RefObject<HTMLElement | null>): (opener: string) => void {
  const [asked, setAsked] = useState<{ opener: string } | null>(null);
  useEffect(() => {
    if (asked && isFocusLost()) focusOpener(root.current, asked.opener);
  }, [asked, root]);
  return useCallback((opener: string) => setAsked({ opener }), []);
}

/** Focuses the first button in `holder` again once `isBusy` ends: a button that is off while it works drops focus. */
export function useFocusAfter(isBusy: boolean, holder: RefObject<HTMLElement | null>): void {
  const wasBusy = useRef(isBusy);
  useEffect(() => {
    if (wasBusy.current && !isBusy && isFocusLost())
      holder.current?.querySelector("button")?.focus();
    wasBusy.current = isBusy;
  }, [isBusy, holder]);
}
