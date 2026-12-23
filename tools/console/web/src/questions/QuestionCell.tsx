// The positioned cell the question dock stands in. Wrap the row a shell wants
// the dialog docked to (the shell's `main`, the phone's tab);
// the children keep the cell's rows. Home's pinned stack is the inline case:
// the caller's own element, with the dock in flow after the children. On the phone
// it also ignores taps on what an open sheet just covered (swapGuard.ts).
import { useState } from "react";
import type { KeyboardEvent, ReactNode, SyntheticEvent } from "react";
import { QuestionDock } from "./QuestionDock";
import styles from "./questions.module.css";
import { makeSheetGuard } from "./swapGuard";

export interface QuestionCellProps {
  children: ReactNode;
  /**
   * Where the dock sits: "desk" bottom right, "phone" a full-width sheet; "inline" in flow after
   * the children (Home's pinned stack, no positioned cell); null renders no dock.
   */
  dock: "desk" | "phone" | "inline" | null;
  /** Shows an agent's conversation (the header's name button); null agent is main. */
  onShowAgent: (agent: string | null) => void;
  /** Extra class for the cell (for "inline", the only class: Home's pinned stack). */
  className?: string;
}

/** A cell holding `children`, with the question dock over its bottom. */
export function QuestionCell({ children, dock, onShowAgent, className }: QuestionCellProps) {
  const [guard] = useState(() => makeSheetGuard());
  const isPhone = dock === "phone";
  // Capture phase, so what was under the sheet never sees the event.
  const ignore = (event: SyntheticEvent) => {
    if (!guard.isCovered()) return;
    event.preventDefault();
    event.stopPropagation();
  };
  // Enter alone: it sends and presses buttons. Focus keys and scrolling pass, and Space on a
  // button ends in a click.
  const ignoreEnter = (event: KeyboardEvent) => {
    if (event.key === "Enter") ignore(event);
  };
  return (
    <div
      className={dock === "inline" ? className : [styles.cell, className].filter(Boolean).join(" ")}
      onClickCapture={isPhone ? ignore : undefined}
      onKeyDownCapture={isPhone ? ignoreEnter : undefined}
    >
      {children}
      {dock && <QuestionDock placement={dock} guard={guard} onShowAgent={onShowAgent} />}
    </div>
  );
}
