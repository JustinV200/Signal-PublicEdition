// Which list is open and which row is selected, plus when typing opens or
// closes it (ds2 4.2) and the click-outside close. The state moves are pure
// (`menuAfterEdit`); the hook adds the document listener.
import { useCallback, useEffect, useState } from "react";
import type { RefObject } from "react";
import type { MenuKind } from "../items/menuItems";

export interface MenuState {
  kind: MenuKind | null;
  /** The row Up / Down moved to; null means the best match. */
  selected: string | null;
  /** Esc closed the `/` menu: it stays closed while the draft is still `/word`. */
  dismissed: boolean;
}

export const CLOSED_MENU: MenuState = { kind: null, selected: null, dismissed: false };

const SLASH_WORD = /^\/\S*$/;
const MODEL_ARGUMENT = /^\/model (\S*)$/;

/** The menu after the draft changed: `/word` opens the `/` menu, a space or an empty box closes it. */
export function menuAfterEdit(draft: string, menu: MenuState): MenuState {
  if (menu.kind === "models") return MODEL_ARGUMENT.test(draft) ? menu : CLOSED_MENU;
  if (SLASH_WORD.test(draft)) {
    if (menu.dismissed) return menu;
    return { ...menu, kind: "slash" };
  }
  if (menu.kind === "skills") return menu;
  return CLOSED_MENU;
}

interface MenuRefs {
  pop: RefObject<HTMLElement | null>;
  button: RefObject<HTMLElement | null>;
  box: RefObject<HTMLElement | null>;
}

export interface MenuControls {
  menu: MenuState;
  open(kind: MenuKind): void;
  /** Closes; `dismiss` (Esc on the `/` menu) keeps it closed while the draft is still `/word`. */
  close(dismiss?: boolean): void;
  select(key: string | null): void;
  afterEdit(draft: string): MenuState;
}

/** True when a click at `target` is outside the open list (the Skills button counts as inside for Skills). */
function isOutside(kind: MenuKind, target: Node, refs: MenuRefs): boolean {
  if (refs.pop.current?.contains(target)) return false;
  const anchor = kind === "skills" ? refs.button : refs.box;
  return !anchor.current?.contains(target);
}

/** The open list's state, with a click outside closing it. */
export function useMenu(refs: MenuRefs): MenuControls {
  const [menu, setMenu] = useState<MenuState>(CLOSED_MENU);
  const { kind } = menu;
  const { pop, button, box } = refs;

  useEffect(() => {
    if (kind === null) return;
    const onPointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && isOutside(kind, event.target, { pop, button, box })) {
        setMenu(CLOSED_MENU);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [kind, pop, button, box]);

  const open = useCallback(
    (next: MenuKind) => setMenu({ kind: next, selected: null, dismissed: false }),
    [],
  );
  const close = useCallback(
    (dismiss = false) =>
      setMenu((now) => ({ ...CLOSED_MENU, dismissed: dismiss && now.kind === "slash" })),
    [],
  );
  const select = useCallback(
    (key: string | null) => setMenu((now) => ({ ...now, selected: key })),
    [],
  );
  const afterEdit = useCallback(
    (draft: string) => {
      // Every keystroke re-selects: `selected: null` means the best match.
      const next = { ...menuAfterEdit(draft, menu), selected: null };
      setMenu(next);
      return next;
    },
    [menu],
  );
  return { menu, open, close, select, afterEdit };
}
