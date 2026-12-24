// The visible Copy context, only beside an error message: that is when an agent is asked for help.
// It answers in its own label, which keeps its width, so nothing beside it moves.
import { useEffect } from "react";
import { Button, COPY_FAILED_NOTE, CopyFallback, Mark, useCopy } from "../ui";
import styles from "./context.module.css";
import type { ContextInfo } from "./contextText";
import { useContextText } from "./useCopyContext";
import { COPIED_MS, COPY_CONTEXT } from "./words";

/** The button; `info` is asked at the click. */
export function CopyContextButton({ info }: { info: () => ContextInfo }) {
  const text = useContextText(info);
  const { outcome, copiedText, copy, reset } = useCopy();
  const isCopied = outcome === "copied";
  useEffect(() => {
    if (!isCopied) return;
    const timer = setTimeout(reset, COPIED_MS);
    return () => clearTimeout(timer);
  }, [isCopied, reset]);
  return (
    <span className={styles.button}>
      <Button onClick={() => copy(text())}>
        <span className={styles.labels}>
          <span className={isCopied ? styles.unseen : undefined}>{COPY_CONTEXT}</span>
          <span role="status" className={isCopied ? undefined : styles.unseen}>
            {isCopied && (
              <>
                <Mark shape="check" /> Copied
              </>
            )}
          </span>
        </span>
      </Button>
      {outcome === "failed" && (
        <>
          <span role="alert">{COPY_FAILED_NOTE}</span>
          <CopyFallback text={copiedText} />
        </>
      )}
    </span>
  );
}
