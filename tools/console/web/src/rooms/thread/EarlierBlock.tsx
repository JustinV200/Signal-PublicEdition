// `Show earlier` at the top of the log, with why it failed. It goes away at the start of the
// thread; the focus it held then goes to the log, not to nowhere.
import { useLayoutEffect, useRef } from "react";
import type { RefObject } from "react";
import { Button, Mark } from "../../ui";
import look from "../look/look.module.css";
import type { ThreadHandle } from "./data/useThread";

export function EarlierBlock({
  handle,
  log,
}: {
  handle: ThreadHandle;
  log: RefObject<HTMLElement | null>;
}) {
  const box = useRef<HTMLDivElement>(null);
  const { isEarlierPending, earlierError } = handle.view;

  // A layout effect's clean-up runs while its element is still in the page, so focus can be asked.
  useLayoutEffect(() => {
    const here = box.current;
    const target = log.current;
    return () => {
      if (here?.contains(document.activeElement)) target?.focus({ preventScroll: true });
    };
  }, [log]);

  return (
    <div ref={box}>
      {earlierError && (
        <p className={look.line} role="alert">
          <span className={look.error}>
            <Mark shape="cross" /> Couldn&apos;t read earlier messages: {earlierError.error}
          </span>
        </p>
      )}
      {/* Never disabled: a disabled button drops the focus. The store ignores a second press. */}
      <Button onClick={handle.showEarlier}>{isEarlierPending ? "Reading…" : "Show earlier"}</Button>
    </div>
  );
}
