// A question asked in place of a row's buttons (the console's confirm pattern): the question,
// `Yes` (`y`) and `No` (`n`, or Escape). It opens with Yes focused, so the keys work at once.
// The keys answer inside the question (default), or anywhere outside a text field with
// `keys="window"` (the hardware pages); either way the key is stopped before the chat box's
// "any letter goes to the box" listener on `window` sees it. A held Enter answers nothing: its
// repeats would press the Yes that just took focus. While `onYes` runs the group reads
// `Working…`. When it closes with focus lost, focus goes back to its opener (returnFocus.ts).
// With `armAfterMs`, Yes and `y` do nothing until that long after it opened.
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Button } from "../Button";
import { answerOf, isArmed, isHeldEnter } from "./confirmKey";
import type { ConfirmAnswer } from "./confirmKey";
import { useReturnFocus } from "./returnFocus";
import { useWindowConfirmKeys } from "./useWindowConfirmKeys";
import styles from "./confirm.module.css";

/** Where the keys answer: inside the question (the default), or anywhere on the page outside a text field (ds6, the hardware pages). */
export type ConfirmKeys = "inside" | "window";

interface ConfirmInPlaceProps {
  question: string;
  /** Runs on Yes. It must not throw: it words its own failure, then the caller closes the question. */
  onYes: () => void | Promise<void>;
  /** No, Escape, or the caller closing it after Yes. */
  onNo: () => void;
  /** Where y / n / Escape answer; default "inside". */
  keys?: ConfirmKeys;
  /** How long Yes ignores presses after opening, for a question that cuts work off. */
  armAfterMs?: number;
}

/** The question with its two answers. */
export function ConfirmInPlace(props: ConfirmInPlaceProps) {
  const { question, onYes, onNo, keys = "inside", armAfterMs = 0 } = props;
  useReturnFocus();
  const [openedAt] = useState(() => Date.now());
  const [isWorking, setIsWorking] = useState(false);
  const buttonsRef = useRef<HTMLSpanElement>(null);

  // Yes takes focus on open, and again after a failed Yes brings the question back (the Working…
  // text had replaced the buttons, so focus had nowhere to stay).
  useEffect(() => {
    if (!isWorking) buttonsRef.current?.querySelector("button")?.focus();
  }, [isWorking]);

  const yes = async () => {
    if (!isArmed(openedAt, Date.now(), armAfterMs)) return;
    setIsWorking(true);
    try {
      await onYes();
    } catch (error) {
      // onYes should word its own failure; if it throws anyway the question stays open and usable.
      console.warn("A confirm's Yes action threw:", error);
      setIsWorking(false);
    }
  };

  const answer = (choice: ConfirmAnswer) => (choice === "yes" ? void yes() : onNo());
  useWindowConfirmKeys(keys === "window" && !isWorking, answer);

  const onKeyDown = (event: KeyboardEvent) => {
    // In both modes: a focused Yes is pressed by Enter whoever hears `y`.
    if (isHeldEnter(event)) return event.preventDefault();
    if (keys !== "inside") return;
    const choice = isWorking ? null : answerOf(event);
    if (choice === null) return;
    event.preventDefault();
    event.nativeEvent.stopPropagation();
    answer(choice);
  };

  if (isWorking) {
    return (
      <span className={styles.confirm} role="status">
        Working…
      </span>
    );
  }
  return (
    <span className={styles.confirm} role="group" aria-label={question} onKeyDown={onKeyDown}>
      {question}
      <span ref={buttonsRef} className={styles.buttons}>
        <Button hint="y" onClick={() => void yes()}>
          Yes
        </Button>
        <Button hint="n" onClick={onNo}>
          No
        </Button>
      </span>
    </span>
  );
}
