// The right-click menu with its one entry, Copy context. It is a native popover: it sits above
// everything, and a click elsewhere or Escape closes it and gives the focus back.
import { useEffect, useLayoutEffect, useRef } from "react";
import { COPY_FAILED_NOTE, CopyFallback, Mark, useCopy } from "../ui";
import { COPIED_MS, COPY_CONTEXT } from "./words";
import styles from "./context.module.css";

export interface MenuPoint {
  x: number;
  y: number;
}

interface ContextMenuProps {
  at: MenuPoint;
  /** Asked at the click. */
  text: () => string;
  onClose: () => void;
}

/** The menu at `at`, moved inside the window where it would stick out. */
export function ContextMenu({ at, text, onClose }: ContextMenuProps) {
  const menuRef = useRef<HTMLDivElement>(null);
  const itemRef = useRef<HTMLButtonElement>(null);
  const { outcome, copiedText, copy } = useCopy();

  useLayoutEffect(() => {
    const menu = menuRef.current;
    if (!menu) return;
    if (!menu.matches(":popover-open")) {
      menu.showPopover();
      itemRef.current?.focus();
    }
    // Again after a failed copy: the box with the text is larger.
    const inside = (point: number, size: number, room: number) =>
      Math.max(0, Math.min(point, room - size));
    menu.style.left = `${inside(at.x, menu.offsetWidth, window.innerWidth)}px`;
    menu.style.top = `${inside(at.y, menu.offsetHeight, window.innerHeight)}px`;
  }, [at, outcome]);

  useEffect(() => {
    if (outcome !== "copied") return;
    const timer = setTimeout(() => menuRef.current?.hidePopover(), COPIED_MS);
    return () => clearTimeout(timer);
  }, [outcome]);

  return (
    <div
      ref={menuRef}
      popover="auto"
      className={styles.menu}
      role={outcome === "failed" ? "group" : "menu"}
      aria-label="For an agent"
      onToggle={(event) => event.newState === "closed" && onClose()}
      // The page's own keys and row clicks must not hear what is meant for the menu.
      onKeyDown={(event) => {
        event.stopPropagation();
        // One entry, so there is nowhere to go: Tab closes it and gives the focus back.
        if (event.key !== "Tab") return;
        event.preventDefault();
        menuRef.current?.hidePopover();
      }}
      onClick={(event) => event.stopPropagation()}
      onContextMenu={(event) => event.stopPropagation()}
    >
      {outcome === "failed" ? (
        <>
          <p role="alert" className={styles.failed}>
            {COPY_FAILED_NOTE}
          </p>
          <CopyFallback text={copiedText} />
        </>
      ) : (
        <button
          ref={itemRef}
          type="button"
          role="menuitem"
          className={styles.item}
          onClick={() => copy(text())}
        >
          {outcome === "copied" ? (
            <span role="status">
              <Mark shape="check" /> Copied
            </span>
          ) : (
            COPY_CONTEXT
          )}
        </button>
      )}
    </div>
  );
}
