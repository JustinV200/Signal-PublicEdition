// What the chat box's Send and placeholder look like (ds3 frame spec 3.8), as pure
// functions: Send waits (a solid border and a tooltip) on an empty draft, and is
// off with its reason in words when Main isn't running; the placeholder shortens
// under 720px.
import type { AgentNode } from "../../../api";
import { sendsToInput } from "../../../keys";
import { isStarterOnly, STARTER_ONLY_REASON } from "../../../ui";

/** Why Send is off with no running Main (a consequence, so shown as a caption). */
export const MAIN_DOWN_REASON = "Main isn't running · start it on Home";
/** Send's tooltip while the draft is empty. */
export const EMPTY_DRAFT_REASON = "type a message first";
// States in which Main can't take a message (anything else, working or not, queues it).
const MAIN_DOWN_STATES: ReadonlySet<string> = new Set(["stopped", "error", "unknown"]);

/** Whether Main is missing, not live, stopped, in error or in a state we don't know. */
export function isMainDown(main: AgentNode | null): boolean {
  return !main || !main.isLive || MAIN_DOWN_STATES.has(main.state);
}

export interface SendLook {
  /** Off, with this caption beside it; undefined when Send can be used. */
  disabledReason?: string;
  /** Off only until the owner types: a solid border and this tooltip. */
  quietReason?: string;
  awaitsInput: boolean;
}

/**
 * Send's look for Main's state and the draft. A draft that is only the starter an
 * Ask Main put in the box (`starter`) waits like an empty one, with its caption.
 */
export function sendLook(
  main: AgentNode | null,
  draft: string,
  starter: string | null = null,
): SendLook {
  if (isMainDown(main)) return { disabledReason: MAIN_DOWN_REASON, awaitsInput: false };
  if (isStarterOnly(draft, starter))
    return { disabledReason: STARTER_ONLY_REASON, awaitsInput: true };
  if (!draft.trim()) return { quietReason: EMPTY_DRAFT_REASON, awaitsInput: true };
  return { awaitsInput: false };
}

/** The box's placeholder: the short form on a narrow window. */
export function chatPlaceholder(name: string, isNarrow: boolean): string {
  return isNarrow ? "Ask Main…" : `Ask Main about ${name}…`;
}

/**
 * Whether a key typed outside a field goes to the strip. Never while the page shows its own
 * box: words meant for that one must not reach Main.
 */
export function takesStrayKey(
  hasOwnBox: boolean,
  ...typed: Parameters<typeof sendsToInput>
): boolean {
  return !hasOwnBox && sendsToInput(...typed);
}
