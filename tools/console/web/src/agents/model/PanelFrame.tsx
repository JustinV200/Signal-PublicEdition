// The box both model panels sit in: a group named for whose model it is, which takes focus when
// it opens and closes on Escape. Once its first control is there (`firstControl`), focus moves
// on to it, and never again, so a tree refresh can't move focus.
import { useEffect, useRef } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import styles from "./model.module.css";
import { nextRow } from "./rowKeys";

interface PanelFrameProps {
  id: string;
  /** Whose model: the agent's or subagent's name. */
  who: string;
  /** A selector for the control that takes focus once it is there. */
  firstControl: string;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Focuses the panel before `Try again` goes away with its press, so focus stays inside and moves
 * on to `firstControl` once that is there.
 */
export function focusPanel(id: string): void {
  document.getElementById(id)?.focus();
}

/** The panel. */
export function PanelFrame({ id, who, firstControl, onClose, children }: PanelFrameProps) {
  const ref = useRef<HTMLDivElement>(null);
  const hasMovedOn = useRef(false);

  useEffect(() => ref.current?.focus(), []);
  useEffect(() => {
    const control = ref.current?.querySelector<HTMLElement>(firstControl);
    if (hasMovedOn.current || !control) return;
    hasMovedOn.current = true;
    if (document.activeElement === ref.current) control.focus();
  });

  // Escape closes, unless a question inside took it. The arrows, Home and End move among the
  // model rows, stopping at the ends.
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.defaultPrevented) return;
    const rows = [...(ref.current?.querySelectorAll<HTMLElement>("[data-model-row]") ?? [])];
    const at = rows.indexOf(event.target as HTMLElement);
    const next = at < 0 ? null : nextRow(event.key, at, rows.length);
    if (event.key !== "Escape" && next === null) return;
    event.preventDefault();
    event.stopPropagation();
    event.nativeEvent.stopPropagation();
    if (next === null) onClose();
    else rows[next].focus();
  };

  return (
    <div
      ref={ref}
      id={id}
      className={styles.panel}
      role="group"
      aria-label={`Model of ${who}`}
      tabIndex={-1}
      data-model-menu
      onKeyDown={onKeyDown}
    >
      {children}
    </div>
  );
}
