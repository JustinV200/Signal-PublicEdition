// The question before a waiting import is removed, used by the review's bar and the list's
// row. It opens with No focused: a key press meant for something else never deletes.
import { useEffect, useRef } from "react";
import { ConfirmInPlace } from "../ui";

const REMOVE_QUESTION = "Remove this waiting import? Its copy is deleted.";

/** Asks in place before a removal; `y` and Yes call `onYes`, `n`, Escape and No call `onNo`. */
export function RemoveQuestion({ onYes, onNo }: { onYes: () => void; onNo: () => void }) {
  const ref = useRef<HTMLSpanElement>(null);
  // A parent's effect runs after the child's, so this takes the focus from Yes to No.
  useEffect(() => {
    ref.current?.querySelectorAll("button")[1]?.focus();
  }, []);
  return (
    <span ref={ref}>
      <ConfirmInPlace question={REMOVE_QUESTION} onYes={onYes} onNo={onNo} />
    </span>
  );
}
