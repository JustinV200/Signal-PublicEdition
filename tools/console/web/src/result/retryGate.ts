// The phone's Retry of a failed action, through the confirm rule: an action the
// rule flags (a load over a drawing, a full calibrate) asks first and runs only
// on yes; any other runs at once. Pure, so the ask-then-run order is testable.
import type { ActionArgs, ActionName, BoardState } from "../api";
import { confirmPrompt } from "../state";

/** Runs one action (the sender's `runAction`, minus its promise). */
type RunAction = (action: ActionName, args?: ActionArgs) => void;

/** A retry's action and args, as the failed row's origin holds them. */
interface RetryTarget {
  action: ActionName;
  args?: ActionArgs;
}

/**
 * Starts a retry: runs it at once and returns null, or runs nothing and returns
 * the question to ask first.
 */
export function startRetry(
  target: RetryTarget,
  board: BoardState | undefined,
  run: RunAction,
): string | null {
  const prompt = confirmPrompt(target.action, target.args, board);
  if (!prompt) run(target.action, target.args);
  return prompt;
}

/** The owner's answer to a retry's question: yes runs the action, no drops it. */
export function answerRetry(target: RetryTarget, yes: boolean, run: RunAction): void {
  if (yes) run(target.action, target.args);
}
