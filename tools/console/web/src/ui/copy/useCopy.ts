// Writing text to the clipboard with the async Clipboard API, and how it went. It can be missing
// or refused (it is not verified in the Edge app window on http://127.0.0.1), so a control that
// uses this shows the text itself after a failure (CopyFallback).
import { useCallback, useState } from "react";

export type CopyOutcome = "idle" | "copied" | "failed";

export interface Copy {
  outcome: CopyOutcome;
  /** The text the last copy was about. */
  copiedText: string;
  copy: (text: string) => void;
  /** Back to `idle`, for a control whose answer goes away. */
  reset: () => void;
}

/** One control's copy: `copy` writes the text, `outcome` says how the last one went. */
export function useCopy(): Copy {
  const [outcome, setOutcome] = useState<CopyOutcome>("idle");
  const [copiedText, setCopiedText] = useState("");
  const fail = (error: unknown) => {
    // Handled by the fallback box; the reason only matters to someone debugging.
    console.warn("clipboard write failed", error);
    setOutcome("failed");
  };
  const copy = (text: string) => {
    setCopiedText(text);
    // `navigator.clipboard` is undefined outside a secure context, so the call itself can throw.
    try {
      navigator.clipboard.writeText(text).then(() => setOutcome("copied"), fail);
    } catch (error) {
      fail(error);
    }
  };
  const reset = useCallback(() => setOutcome("idle"), []);
  return { outcome, copiedText, copy, reset };
}
