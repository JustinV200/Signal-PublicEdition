// The two steps before a close confirm: `Checking…` while the server looks at what a close
// would cancel or leave behind, then the question. The load never throws (a failed check still
// asks, with what wasn't checked in the words), so the owner is never blocked by the checker.
// The `Checking…` step removes the button that had focus, so the confirm has no opener to give
// focus back to; this hook does it instead: back at idle with focus lost, the control's own
// button (found inside `anchorRef`'s element) gets focus again.
import { useCallback, useEffect, useRef, useState } from "react";
import { isFocusLost } from "../../../../ui";

/** idle: nothing open; checking: waiting on the server; asking: the confirm with its data. */
export type CloseStep<T> = { kind: "idle" } | { kind: "checking" } | { kind: "asking"; data: T };

/**
 * @param load Reads what the question needs; must resolve (map a failure to a stand-in).
 * @returns The step, `start` (begin checking), `stop` (back to idle: No, or after Yes) and
 *   `anchorRef`, to put on an element that wraps the control's button.
 */
export function useCloseCheck<T>(load: () => Promise<T>) {
  const [step, setStep] = useState<CloseStep<T>>({ kind: "idle" });
  const anchorRef = useRef<HTMLSpanElement>(null);
  const wasOpen = useRef(false);
  const start = useCallback(() => {
    setStep({ kind: "checking" });
    void load().then((data) => setStep({ kind: "asking", data }));
  }, [load]);
  const stop = useCallback(() => setStep({ kind: "idle" }), []);

  useEffect(() => {
    const isOpen = step.kind !== "idle";
    if (wasOpen.current && !isOpen && isFocusLost())
      anchorRef.current?.querySelector("button")?.focus();
    wasOpen.current = isOpen;
  }, [step.kind]);

  return { step, start, stop, anchorRef };
}
