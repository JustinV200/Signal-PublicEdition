// Where focus and scroll go: to a newly opened pane, back to the list's row (and its scroll)
// when a stacked pane closes, and back onto the page whenever it was on something removed.
import { useEffect, useRef } from "react";
import type { RefObject } from "react";
import { listScroll, noteListScroll } from "./nav";
import { focusMove, isOutside, pickRow } from "./paneFocus";
import { useFocusRescue } from "./useFocusRescue";

interface PaneFocus {
  /** The open pane's key; null when the list (or the empty pane) shows. */
  paneKey: string | null;
  /** The room the pane is about; null for none. */
  paneRoom: string | null;
  isRoom: boolean;
  isStacked: boolean;
  lastRoom: string | null;
  rootRef: RefObject<HTMLDivElement | null>;
  paneRef: RefObject<HTMLDivElement | null>;
}

const HEADING = "h3[tabindex], [data-place-heading]";

function focusPane(pane: HTMLDivElement): void {
  // The pane may have focused a field itself.
  if (pane.contains(document.activeElement)) return;
  const heading = pane.querySelector<HTMLElement>(HEADING);
  (heading ?? pane).focus();
}

function focusRow(root: HTMLElement, wanted: readonly (string | null)[]): void {
  const rows = [...root.querySelectorAll<HTMLElement>("[data-room]")];
  const id = pickRow(
    rows.map((element) => element.dataset.room ?? ""),
    wanted,
  );
  const row = rows.find((element) => element.dataset.room === id);
  const target = row ?? root.querySelector<HTMLElement>("[data-list-head] button");
  target?.focus({ preventScroll: true });
  // The noted scroll may be old, or the row may have moved: focus is never out of sight.
  target?.scrollIntoView({ block: "nearest" });
}

/** Call the result just before a pane replaces the list: it notes the list's scroll. */
export function usePaneFocus(focus: PaneFocus): () => void {
  const { paneKey, paneRoom, isRoom, isStacked, lastRoom, rootRef, paneRef } = focus;
  // The first pane isn't "opened": coming back to the tab keeps focus where it is.
  const seen = useRef({ key: paneKey, room: paneRoom });

  useEffect(() => {
    const before = seen.current;
    seen.current = { key: paneKey, room: paneRoom };
    if (before.key === paneKey) return;
    const root = rootRef.current;
    if (!root) return;
    const isElsewhere = isOutside<Node>(document.activeElement, document.body, root);
    const to = focusMove({ key: paneKey, isRoom, isStacked, isElsewhere });
    if (to === "list") {
      const scroller = root.closest("main");
      if (scroller) scroller.scrollTop = listScroll();
      focusRow(root, [before.room, lastRoom]);
    } else if (to === "pane") {
      if (isStacked) root.scrollIntoView({ block: "nearest" });
      if (paneRef.current) focusPane(paneRef.current);
    }
  }, [paneKey, paneRoom, isRoom, isStacked, lastRoom, rootRef, paneRef]);

  // Focus left the page: to the open pane, or to the list if there is none.
  useFocusRescue(rootRef, () => {
    if (paneRef.current) focusPane(paneRef.current);
    else if (rootRef.current) focusRow(rootRef.current, [paneRoom, lastRoom]);
  });

  return () => noteListScroll(rootRef.current?.closest("main")?.scrollTop ?? 0);
}
