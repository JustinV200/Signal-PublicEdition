// Which answer a key press gives an in-place question: `y` yes, `n` or Escape no, anything
// else (a key held with Ctrl, Meta or Alt, or one typed in a text field) none. Pure, so the
// keys are testable.

/** What a key press answers. */
export type ConfirmAnswer = "yes" | "no";

/** The key press fields this reads (a KeyboardEvent has them all). */
export interface ConfirmKeyEvent {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  target?: EventTarget | null;
}

const FIELD_TAGS = new Set(["INPUT", "TEXTAREA", "SELECT"]);

/** Whether a key event came from somewhere the reader is typing. */
function isTyping(target: EventTarget | null | undefined): boolean {
  // Duck-typed (no `instanceof HTMLElement`) so the rule is testable without a DOM.
  const element = target as { tagName?: string; isContentEditable?: boolean } | null | undefined;
  return Boolean(element?.isContentEditable) || FIELD_TAGS.has(element?.tagName ?? "");
}

/**
 * Whether this is Enter repeating while held. The press that opened the question would go on to
 * press the Yes that took focus, so the question must refuse it.
 */
export function isHeldEnter(event: { key: string; repeat: boolean }): boolean {
  return event.key === "Enter" && event.repeat;
}

/**
 * Whether a question opened at `openedAt` takes a Yes at `now` (both epoch ms). One that asks
 * for a pause ignores the second press of a double click.
 */
export function isArmed(openedAt: number, now: number, armAfterMs: number): boolean {
  return now - openedAt >= armAfterMs;
}

/** The answer `event` gives, or null when it isn't one. */
export function answerOf(event: ConfirmKeyEvent): ConfirmAnswer | null {
  if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return null;
  if (event.key === "y") return "yes";
  if (event.key === "n" || event.key === "Escape") return "no";
  return null;
}
