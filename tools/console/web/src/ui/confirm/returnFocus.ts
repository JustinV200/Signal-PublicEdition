// Gives focus back to the control that opened an in-place question once the question goes.
// The caller swaps the opener for the question and back, so the opener that returns is a new
// node: it is found again by its tag and words inside the nearest ancestor that stayed.
import { useEffect, useState } from "react";

/** How many of the opener's ancestors are kept: a caller may swap out a wrapper or two too. */
const MAX_ANCESTORS = 3;

/** What had focus when the question opened. */
export interface Opener {
  /** Upper-case tag name, e.g. "BUTTON" (or "INPUT" for Enter in a field). */
  tag: string;
  /** Its textContent then (a Button's label plus its hint). */
  text: string;
  /** Its parent first, then up to MAX_ANCESTORS - 1 more; a removed node keeps no parent, so they are read now. */
  ancestors: Element[];
}

/** Whether focus is lost: nothing, or the page body, has it. */
export function isFocusLost(): boolean {
  // `!active`, not `=== null`: a test stubs `document` with no activeElement.
  const active = document.activeElement;
  return !active || active === document.body;
}

/** What has focus now, or null without a DOM (the SSR tests) or when focus is lost. */
export function readOpener(): Opener | null {
  if (typeof document === "undefined" || isFocusLost()) return null;
  const active = document.activeElement as Element;
  const ancestors: Element[] = [];
  for (let parent = active.parentElement; parent && ancestors.length < MAX_ANCESTORS;) {
    ancestors.push(parent);
    parent = parent.parentElement;
  }
  if (ancestors.length === 0) return null;
  return { tag: active.tagName, text: active.textContent ?? "", ancestors };
}

/** The element to focus again: the first `tag` with the same text in the first ancestor still connected; else null. */
export function findOpener(opener: Opener): HTMLElement | null {
  const scope = opener.ancestors.find((element) => element.isConnected);
  if (!scope) return null;
  const candidates = [...scope.querySelectorAll<HTMLElement>(opener.tag)];
  return candidates.find((element) => element.textContent === opener.text) ?? null;
}

/** Call in a question: when it unmounts and focus is lost, focus goes back to its opener. */
export function useReturnFocus(): void {
  // Read during the first render on purpose: by the first effect the opener has been removed
  // and focus is already on <body>.
  const [opener] = useState(readOpener);
  useEffect(
    () => () => {
      // Cleanup runs after React removed the question and mounted the new opener in the same
      // commit, so findOpener sees the new node. Only lost focus triggers it: focus that moved
      // somewhere real (a tab, another field) stays where the reader put it. No fallback to
      // "first button": a pending opener reads `Working…` and is disabled, so finding nothing is right.
      if (opener && isFocusLost()) findOpener(opener)?.focus();
    },
    [opener],
  );
}
