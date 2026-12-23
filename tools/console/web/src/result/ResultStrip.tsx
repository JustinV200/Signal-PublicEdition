// The result strip: one line on the phone's Voice tab, saying what the last
// button did: `<action> · done: <result>` for 30 s, or `<action> ·
// failed: <error>` with Retry and Dismiss until dismissed or another action
// runs. Its row is always there, empty when idle, so a result arriving never
// moves the view. Only the words are the `role="status"`
// live region, so a screen reader never reads the buttons with each change.
// Used by the phone page's Voice tab (mobile).
import { useEffect, useState } from "react";
import type { ActionArgs, ActionName } from "../api";
import { InlineConfirm } from "../settingskit";
import { confirmPrompt, doneClearsAt, lastActionRow, useStore } from "../state";
import type { LocalMessage } from "../state";
import { Button } from "../ui";
import { answerRetry, startRetry } from "./retryGate";
import styles from "./result.module.css";

interface ResultStripProps {
  /** Id of the failed row the owner dismissed; it stays hidden. */
  dismissedId: string | null;
  onDismiss: (id: string) => void;
  /** Runs after Retry or Dismiss, which leave with the result. */
  afterClick?: () => void;
}

/** `<action> · done: <result>` or `<action> · failed: <error>`, in words. */
function resultWords(row: LocalMessage): { verdict: string; detail?: string } {
  if (row.delivery === "failed") return { verdict: "failed", detail: row.error ?? "not delivered" };
  return { verdict: "done", detail: row.result };
}

/**
 * Moves the strip's clock to `clearsAt` when that time comes: one timeout per
 * shown done result instead of a ticker while the strip is up.
 */
function useClearAt(clearsAt: number | null, setNow: (now: number) => void): void {
  useEffect(() => {
    if (clearsAt === null) return;
    // At least clearsAt, so a timer that fires a hair early still clears it.
    const timer = setTimeout(() => setNow(Math.max(Date.now(), clearsAt)), clearsAt - Date.now());
    return () => clearTimeout(timer);
  }, [clearsAt, setNow]);
}

/** The strip's fixed row, filled while the last action has a result to show. */
export function ResultStrip({ dismissedId, onDismiss, afterClick }: ResultStripProps) {
  const { state, sender } = useStore();
  // Read once at mount, then moved only by useClearAt: a done that lands later is
  // newer than this, so it shows until its own timeout moves the clock past it.
  const [now, setNow] = useState(() => Date.now());
  const row = lastActionRow(state.messages, now);
  useClearAt(row ? doneClearsAt(row) : null, setNow);
  const shown = row && row.id !== dismissedId ? row : null;
  const words = shown ? resultWords(shown) : null;
  const detail = words?.detail ? `: ${words.detail}` : "";
  // The failed row whose Retry is waiting on a yes / no (a flagged action asks first).
  const [askingId, setAskingId] = useState<string | null>(null);
  const run = (action: ActionName, args?: ActionArgs) => void sender.runAction(action, args);
  const target = shown?.origin?.kind === "action" ? shown.origin : null;
  const question =
    shown && target && shown.id === askingId
      ? confirmPrompt(target.action, target.args, state.server?.board)
      : null;

  // Retry asks first when the confirm rule flags the action (a load over a
  // drawing put up since), else runs at once. The buttons leave with the result,
  // so afterClick can move focus on instead of leaving it on the page body.
  function retry(): void {
    if (!shown || !target) return;
    if (startRetry(target, state.server?.board, run)) setAskingId(shown.id);
    else afterClick?.();
  }
  function answer(yes: boolean): void {
    if (target) answerRetry(target, yes, run);
    setAskingId(null);
    afterClick?.();
  }
  function dismiss(): void {
    if (shown) onDismiss(shown.id);
    afterClick?.();
  }

  return (
    <div className={styles.strip}>
      <div className={`frame ${styles.stripRow}`}>
        {/* Always there (empty when idle), so the live region exists before it
            fills. One line at any width: a long error ends in an ellipsis, with
            the whole line as its tooltip (and in full in Chat's row). */}
        <span
          className={styles.stripWords}
          role="status"
          title={shown && words ? `${shown.text} · ${words.verdict}${detail}` : undefined}
        >
          {shown && words && (
            <>
              {shown.text} ·{" "}
              <span className={words.verdict === "failed" ? styles.stripFailed : undefined}>
                {words.verdict}
              </span>
              {detail}
            </>
          )}
        </span>
        {question && <InlineConfirm question={question} onAnswer={answer} />}
        {words?.verdict === "failed" && !question && (
          <>
            <Button onClick={retry}>Retry</Button>
            <Button onClick={dismiss}>Dismiss</Button>
          </>
        )}
      </div>
    </div>
  );
}
