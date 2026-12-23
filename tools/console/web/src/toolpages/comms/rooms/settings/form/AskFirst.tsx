// A question before something is given. `ConfirmInPlace` focuses Yes and answers to `y`, so
// it is for places where nothing is given; here Cancel has focus and yes waits a moment.
import { useEffect, useRef, useState } from "react";
import { look } from "../../../../../rooms";
import { Button, isFocusLost } from "../../../../../ui";
import { ARM_MS } from "../../join/summary";

export interface AskFirstProps {
  question: string;
  /** The yes button's words: what it does. */
  yes: string;
  onYes(): void;
  /** Cancel, or Escape. The caller keeps the control that opened this on screen. */
  onNo(): void;
}

export function AskFirst({ question, yes, onYes, onNo }: AskFirstProps) {
  const [isArmed, setIsArmed] = useState(false);
  const cancelRef = useRef<HTMLSpanElement>(null);
  // Read on the first render: the opener still has focus. None without a DOM (SSR tests).
  const [opener] = useState(() =>
    typeof document === "undefined" ? null : (document.activeElement as HTMLElement | null),
  );

  useEffect(() => {
    cancelRef.current?.querySelector("button")?.focus();
    const timer = setTimeout(() => setIsArmed(true), ARM_MS);
    return () => {
      clearTimeout(timer);
      if (isFocusLost() && opener?.isConnected) opener.focus();
    };
  }, [opener]);

  return (
    <div
      className={look.field}
      role="group"
      aria-label={question}
      onKeyDown={(event) => {
        if (event.key !== "Escape") return;
        event.stopPropagation();
        onNo();
      }}
    >
      <p>{question}</p>
      <div className={look.buttons}>
        <span ref={cancelRef}>
          <Button onClick={onNo}>Cancel</Button>
        </span>
        <Button offReason={isArmed ? undefined : "one moment"} onClick={onYes}>
          {yes}
        </Button>
      </div>
    </div>
  );
}
