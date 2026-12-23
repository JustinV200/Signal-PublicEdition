// A y / n question shown in place in Settings (Undo last update, turning Full
// auto on): input's ConfirmLine. The shell's keys send a printable key to the
// composer, so this wrapper takes y, n and Esc itself and keeps them from the
// window handler.
import type { KeyboardEvent } from "react";
import { ConfirmLine } from "../input";

interface InlineConfirmProps {
  /** The question, e.g. "Undo the last update? Your own edits stay." */
  question: string;
  /** The answer: true for yes; either way the caller closes the question. */
  onAnswer: (yes: boolean) => void;
}

/** The question line with Yes / No; y, n and Esc answer it too. */
export function InlineConfirm({ question, onAnswer }: InlineConfirmProps) {
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const key = event.key.toLowerCase();
    if (event.repeat || (key !== "y" && key !== "n" && key !== "escape")) return;
    event.preventDefault();
    event.stopPropagation();
    onAnswer(key === "y");
  };
  return (
    <div onKeyDown={onKeyDown}>
      <ConfirmLine prompt={question} onYes={() => onAnswer(true)} onNo={() => onAnswer(false)} />
    </div>
  );
}
