// Copy context for one row or header: spread `onContextMenu` on its element and put `menu`
// inside it. Right-click opens the menu, and so do the Menu key and Shift+F10 on anything
// focused in it. A long press on a touch screen, a right-click in a text box or link, and one on
// selected text keep the browser's own menu.
import { useContext, useState } from "react";
import type { MouseEvent, ReactNode } from "react";
import { ContextMenu } from "./ContextMenu";
import type { MenuPoint } from "./ContextMenu";
import { contextText } from "./contextText";
import type { ContextInfo } from "./contextText";
import { SignalFolder } from "./folder";

/** Builds the text at the click, so its time and facts are of that moment. */
export function useContextText(info: () => ContextInfo): () => string {
  const folder = useContext(SignalFolder);
  return () => contextText(info(), { now: new Date(), folder });
}

/** Whether the browser's own menu is the useful one here. */
function keepsBrowserMenu(event: MouseEvent<HTMLElement>): boolean {
  const { nativeEvent, target, currentTarget } = event;
  if (nativeEvent instanceof PointerEvent && nativeEvent.pointerType === "touch") return true;
  if (target instanceof Element && target.closest("input, textarea, select, a[href]")) return true;
  const selection = window.getSelection();
  return Boolean(selection?.toString()) && Boolean(selection?.containsNode(currentTarget, true));
}

export interface CopyContext {
  onContextMenu: (event: MouseEvent<HTMLElement>) => void;
  /** The open menu, or null. */
  menu: ReactNode;
}

/**
 * The right-click of one thing. With one inside another, the inner one answers.
 *
 * @param info What to say about it; asked when Copy context is picked.
 */
export function useCopyContext(info: () => ContextInfo): CopyContext {
  const [at, setAt] = useState<MenuPoint | null>(null);
  const text = useContextText(info);
  const onContextMenu = (event: MouseEvent<HTMLElement>) => {
    event.stopPropagation();
    if (keepsBrowserMenu(event)) return;
    event.preventDefault();
    setAt({ x: event.clientX, y: event.clientY });
  };
  return {
    onContextMenu,
    menu: at && <ContextMenu at={at} text={text} onClose={() => setAt(null)} />,
  };
}
