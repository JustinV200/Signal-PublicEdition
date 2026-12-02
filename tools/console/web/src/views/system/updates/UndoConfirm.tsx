// The Updates card's y / n question before an undo, the input line's ConfirmLine
// shown in place. The global y / n keys only answer the input line's own
// questions (and a printable key would jump to the input), so this wrapper
// takes y, n and Esc itself and keeps them from the window handler.
import type { KeyboardEvent } from "react";
import { ConfirmLine } from "../../../input";

const QUESTION = "Undo the last update? Your own edits stay.";

interface UndoConfirmProps {
  /** The answer: yes runs the undo; either way the question closes. */
  onAnswer: (yes: boolean) => void;
}

/** The question line with Yes / No. */
export function UndoConfirm({ onAnswer }: UndoConfirmProps) {
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const key = event.key.toLowerCase();
    if (event.repeat || (key !== "y" && key !== "n" && key !== "escape")) return;
    event.preventDefault();
    event.stopPropagation();
    onAnswer(key === "y");
  };
  return (
    <div onKeyDown={onKeyDown}>
      <ConfirmLine prompt={QUESTION} onYes={() => onAnswer(true)} onNo={() => onAnswer(false)} />
    </div>
  );
}
