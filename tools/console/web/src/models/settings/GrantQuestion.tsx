// A question that gives an abliterated model something: the safe answer has focus, the yes
// waits a moment, and no letter key says yes.
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, MouseEvent, ReactNode } from "react";
import { Button } from "../../ui";
import styles from "./settings.module.css";

const YES_DELAY_MS = 600;

interface GrantQuestionProps {
  title: string;
  children?: ReactNode;
  yes: string;
  no: string;
  /** Why the yes can't be given yet. */
  yesOff?: string;
  /** Asked as the question appears; false leaves focus where the person has it. */
  mayTakeFocus?: () => boolean;
  onYes: () => void;
  onNo: () => void;
}

export function GrantQuestion({
  title,
  children,
  yes,
  no,
  yesOff,
  mayTakeFocus,
  onYes,
  onNo,
}: GrantQuestionProps) {
  const noRef = useRef<HTMLSpanElement>(null);
  const [isReady, setIsReady] = useState(false);
  useEffect(() => {
    if (mayTakeFocus?.() ?? true) noRef.current?.querySelector("button")?.focus();
    const timer = setTimeout(() => setIsReady(true), YES_DELAY_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only as it appears.
  }, []);
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    // In a box, Escape would throw away what was typed and what the question is about.
    if ((event.target as HTMLElement).tagName === "INPUT") return;
    onNo();
  };
  // detail > 1 is the second click of a double click, which wasn't meant for this button.
  const answerYes = (event: MouseEvent) => {
    // A greyed yes can still be clicked on its caption.
    if (isReady && !yesOff && event.detail < 2) onYes();
  };
  return (
    <div className={styles.grant} role="alertdialog" aria-label={title} onKeyDown={onKeyDown}>
      <p>
        <b>{title}</b>
      </p>
      {children}
      <div className={styles.capRow}>
        <span onClickCapture={answerYes}>
          {/* The span reads the click, to tell a double click's second one. */}
          <Button disabledReason={yesOff} onClick={() => {}}>
            {yes}
          </Button>
        </span>
        <span ref={noRef}>
          <Button onClick={onNo}>{no}</Button>
        </span>
      </div>
    </div>
  );
}
