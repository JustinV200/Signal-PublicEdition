// When a box's draft is kept or cleared, as pure functions. A room's box is
// locked while its send is out and any change to it clears the failure, so
// Retry always sends what the box shows. Home's box is never locked.
import type { ComposerMessage } from "../seam";
import { isPickLive } from "../send/slashDraft";
import type { Picked } from "../send/slashDraft";
import { sentPatch } from "./boxStore";
import type { BoxState } from "./boxStore";

/** How one send ended. */
export type Attempt =
  | { kind: "sent" }
  | { kind: "kept"; words: string | null }
  | { kind: "failed"; words: string }
  | { kind: "signedOut" };

/** True while nothing in the box may change. */
export function isLocked(box: BoxState, isHome: boolean): boolean {
  return box.pending && !isHome;
}

/** What a finished send does to its box, as the box is now. */
export function afterAttempt(
  attempt: Attempt,
  message: ComposerMessage,
  box: BoxState,
): Partial<BoxState> {
  if (attempt.kind === "sent") {
    return { ...sentPatch(box, message.text), problem: null, pending: false };
  }
  if (attempt.kind === "failed") {
    return { pending: false, problem: { words: attempt.words, retry: message } };
  }
  if (attempt.kind === "kept" && attempt.words !== null) {
    return { pending: false, problem: { words: attempt.words, retry: null } };
  }
  return { pending: false };
}

/** What typing does; null when the box is locked. */
export function editPatch(box: BoxState, draft: string, isHome: boolean): Partial<BoxState> | null {
  if (isLocked(box, isHome)) return null;
  return { draft, picked: isPickLive(draft, box.picked) ? box.picked : null, problem: null };
}

/** What picking a row does; null when the box is locked. Home keeps its refusal line. */
export function pickPatch(
  box: BoxState,
  draft: string,
  picked: Picked | null,
  isHome: boolean,
): Partial<BoxState> | null {
  if (isLocked(box, isHome)) return null;
  return isHome ? { draft, picked } : { draft, picked, problem: null };
}
