// One Send through a composer target, from one box: the result is written into
// that box, whether or not it is still on screen.
import { UnauthorizedError } from "../../../../api";
import { useStore } from "../../../../state";
import type { BoxStore } from "../draft/boxStore";
import { afterAttempt } from "../draft/rules";
import type { Attempt } from "../draft/rules";
import type { ComposerMessage, ComposerTarget } from "../seam";

/** Calls `target.send` and never throws; `onWait` runs only when the reply is a promise. */
export async function attemptSend(
  target: ComposerTarget,
  message: ComposerMessage,
  onWait: () => void,
): Promise<Attempt> {
  try {
    const reply = target.send(message);
    if (!(reply instanceof Promise)) return reply;
    onWait();
    return await reply;
  } catch (failure) {
    if (failure instanceof UnauthorizedError) return { kind: "signedOut" };
    return { kind: "failed", words: failure instanceof Error ? failure.message : String(failure) };
  }
}

/** Sends from `box`; null when nothing went out (the target is off, or a send is already out). */
export async function sendFrom(
  box: BoxStore,
  target: ComposerTarget,
  message: ComposerMessage,
): Promise<Attempt | null> {
  if (target.offReason !== null || box.get().pending) return null;
  box.set({ problem: null });
  const attempt = await attemptSend(target, message, () => box.set({ pending: true }));
  box.set(afterAttempt(attempt, message, box.get()));
  return attempt;
}

/** The composer's sender; resolves true when it was sent. */
export function useSend(target: ComposerTarget, box: BoxStore) {
  const { dispatch } = useStore();
  return async (message: ComposerMessage): Promise<boolean> => {
    const attempt = await sendFrom(box, target, message);
    if (attempt?.kind === "signedOut") dispatch({ type: "auth", auth: "out" });
    return attempt?.kind === "sent";
  };
}
