// The dialog's keys (ds2 6.1): Esc hides it (never skips), Up/Down move between
// the options and Other's field, Enter on an option picks it and answers when
// every question has an answer, Enter in Other's field answers (on a room's
// question Enter only picks: see `enterPick`). Every handled
// key stops here, so the shells' window key handlers don't also act on it.
import type { KeyboardEvent } from "react";

const STOP_SELECTOR = "[data-stop]";

export interface QuestionKeyOptions {
  /** Esc: collapses the dialog (the caller also returns focus to the composer). */
  onHide: () => void;
  /** Enter on an option button; `option` is its index, or "other" for Other's own button. */
  onEnterOption: (questionIndex: number, option: number | "other") => void;
  /** Enter in Other's text field. */
  onEnterOther: (questionIndex: number) => void;
}

/** Moves focus to the next (or previous) `[data-stop]` control in the dialog, wrapping. */
function moveFocus(dialog: HTMLElement, step: 1 | -1): void {
  const stops = [...dialog.querySelectorAll<HTMLElement>(STOP_SELECTOR)];
  const at = stops.indexOf(document.activeElement as HTMLElement);
  stops[(at + step + stops.length) % stops.length]?.focus();
}

/** Enter on an option, Other's button or Other's field (each names its question). Returns whether it was one. */
function enterKey(target: HTMLElement, options: QuestionKeyOptions): boolean {
  if (target.dataset.question === undefined) return false;
  const questionIndex = Number(target.dataset.question);
  if (target.tagName === "INPUT") options.onEnterOther(questionIndex);
  else if (target.dataset.other !== undefined) options.onEnterOption(questionIndex, "other");
  else options.onEnterOption(questionIndex, Number(target.dataset.option));
  return true;
}

/** Acts on the key; returns whether the dialog handled it. */
function handleKey(event: KeyboardEvent<HTMLDialogElement>, options: QuestionKeyOptions): boolean {
  const target = event.target as HTMLElement;
  if (event.key === "Escape") {
    options.onHide();
    return true;
  }
  const isArrow = event.key === "ArrowDown" || event.key === "ArrowUp";
  if (isArrow && target.matches(STOP_SELECTOR)) {
    moveFocus(event.currentTarget, event.key === "ArrowDown" ? 1 : -1);
    return true;
  }
  return event.key === "Enter" && enterKey(target, options);
}

/** Builds the dialog's `onKeyDown`. A plain function: it uses no hook. */
export function questionKeyHandler(options: QuestionKeyOptions) {
  return (event: KeyboardEvent<HTMLDialogElement>): void => {
    if (!handleKey(event, options)) return;
    event.preventDefault();
    event.stopPropagation();
  };
}
