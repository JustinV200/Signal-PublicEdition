// The fold under long words, for messages and replies alike. Part of rooms/said.
import { useLayoutEffect, useRef, useState } from "react";
import { Button, formatSize } from "../../ui";
import styles from "./said.module.css";

/** Whether a long text is open, and how to set it. */
export function useFold() {
  return useState(false);
}

/**
 * A ref for the button's box: after folding (never on mount or unfolding) it is brought back
 * into view, so the reader stays at what they pressed.
 */
export function useShowAfterFold(isOpen: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  const wasOpen = useRef(isOpen);
  useLayoutEffect(() => {
    if (wasOpen.current && !isOpen) ref.current?.scrollIntoView({ block: "nearest" });
    wasOpen.current = isOpen;
  }, [isOpen]);
  return ref;
}

export interface FoldButtonProps {
  isOpen: boolean;
  onToggle(): void;
  /** The whole source text, for its size. */
  text: string;
  /** Said after the size, when opening does something the reader should know first. */
  note?: string;
}

/** `Show the rest (12 KB)` / `Show less`. */
export function FoldButton({ isOpen, onToggle, text, note = "" }: FoldButtonProps) {
  const ref = useShowAfterFold(isOpen);
  const size = formatSize(new TextEncoder().encode(text).length);
  return (
    <div ref={ref} className={styles.fold}>
      <Button onClick={onToggle} expanded={isOpen}>
        {isOpen ? "Show less" : `Show the rest (${size}${note})`}
      </Button>
    </div>
  );
}
