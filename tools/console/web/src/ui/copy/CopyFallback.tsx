// What a copy control shows when the clipboard refused: the text in a read-only box, focused and
// selected, so Ctrl+C is all that's left.
import { useEffect, useRef } from "react";
import styles from "./copy.module.css";

/** Said beside the box. */
export const COPY_FAILED_NOTE = "Couldn't copy here. The text is selected below: press Ctrl+C.";
const MAX_FALLBACK_ROWS = 6;

/** The box, with `text` selected as soon as it shows. */
export function CopyFallback({ text }: { text: string }) {
  const boxRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    boxRef.current?.focus();
    boxRef.current?.select();
  }, [text]);
  return (
    <textarea
      ref={boxRef}
      className={styles.fallback}
      readOnly
      value={text}
      rows={Math.min(MAX_FALLBACK_ROWS, text.split("\n").length)}
      aria-label="text to copy"
    />
  );
}
