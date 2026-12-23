// Acts on a key pressed in the box or the list while a list may be open:
// Up / Down move the selection, Enter picks, Esc closes, a letter jumps (the
// Skills listbox); a greyed row typed in full takes no Enter. Whatever it doesn't use (send, recall) is handed back.
import type { KeyboardEvent } from "react";
import { composerKey } from "../composerKeys";
import type { KeyMove } from "../composerKeys";
import { greyedNamed, jumpKey, moveKey } from "../items/menuItems";
import type { MenuGroup, MenuItem, MenuKind } from "../items/menuItems";

export interface ListKeyContext {
  kind: MenuKind | null;
  groups: MenuGroup[];
  /** The selected row's key, and the keys Up / Down can reach. */
  selected: string | null;
  keys: string[];
  /** The key went to the Skills listbox, not the box. */
  inList: boolean;
  /** What follows the `/` while the `/` menu is open; "" otherwise. */
  query: string;
  select(key: string | null): void;
  pick(item: MenuItem): void;
  close(dismiss: boolean): void;
  /** Puts focus back in this composer's box. */
  focusBox(): void;
}

/** What the list does with this key; returns "send", "recallOlder" or "recallNewer" for the composer, else null. */
export function handleListKey(event: KeyboardEvent, c: ListKeyContext): KeyMove {
  if (event.ctrlKey || event.metaKey || event.altKey) return null;
  const move = composerKey({
    key: event.key,
    shiftKey: event.shiftKey,
    isComposing: event.nativeEvent.isComposing,
    menuOpen: c.kind !== null,
    inList: c.inList,
  });
  const item = c.groups.flatMap((group) => group.items).find((row) => row.key === c.selected);
  if (move === "menuPick" && !item) {
    // A greyed row typed in full takes no Enter (ds2 4.2): its reason is already on the row.
    if (greyedNamed(c.groups, c.query)) {
      event.preventDefault();
      event.stopPropagation();
      return null;
    }
    // Enter with nothing to pick falls through to Send (the server words the refusal).
    return c.inList ? null : "send";
  }
  if (typeof move === "string" && !move.startsWith("menu")) return move;
  if (move === null) return null;
  // Tab keeps its default (focus moves on); every other list key is ours alone,
  // and stopping it keeps the shell's window handler from taking a letter.
  if (event.key !== "Tab") event.preventDefault();
  event.stopPropagation();
  if (typeof move === "object") c.select(jumpKey(c.groups, move.jump) ?? c.selected);
  else if (move === "menuNext") c.select(moveKey(c.keys, c.selected, 1));
  else if (move === "menuPrev") c.select(moveKey(c.keys, c.selected, -1));
  else if (move === "menuPick" && item) c.pick(item);
  else {
    c.close(event.key === "Escape");
    if (c.inList) c.focusBox();
  }
  return null;
}
