// The window-wide keys of an in-place question (ds6 spec 0, the hardware pages): y, n and
// Escape answer it wherever focus is, except in a text field. The listener is on `window` in
// the capture phase and stops the key, so the chat box's "any letter goes to the box" listener
// and the shell's Escape never see it.
import { useEffect } from "react";
import { answerOf } from "./confirmKey";
import type { ConfirmAnswer } from "./confirmKey";

/** While `isActive`, calls `onAnswer` for y / n / Escape pressed anywhere outside a field. */
export function useWindowConfirmKeys(
  isActive: boolean,
  onAnswer: (answer: ConfirmAnswer) => void,
): void {
  useEffect(() => {
    if (!isActive) return;
    const handler = (event: KeyboardEvent) => {
      const answer = answerOf(event);
      if (answer === null) return;
      event.preventDefault();
      event.stopPropagation();
      onAnswer(answer);
    };
    window.addEventListener("keydown", handler, { capture: true });
    return () => window.removeEventListener("keydown", handler, { capture: true });
  }, [isActive, onAnswer]);
}
