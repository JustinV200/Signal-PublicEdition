// The composer's menu wiring: which list is open, what it holds, and what typing
// and picking do to the box. ComposerBox.tsx keeps the layout and Send; the keys
// are in listKeys.ts.
import type { KeyboardEvent, RefObject } from "react";
import { SKILLS_SECTION_ID } from "../../../../skills";
import { useStore } from "../../../../state";
import type { KeyMove } from "../composerKeys";
import type { BoxStore } from "../draft/boxStore";
import { editPatch, isLocked, pickPatch } from "../draft/rules";
import { bestKey, modelGroups, pickableKeys } from "../items/menuItems";
import type { MenuGroup, MenuItem, MenuKind } from "../items/menuItems";
import type { CommandSource } from "../seam";
import { draftAfterPick } from "../send/slashDraft";
import { handleListKey } from "./listKeys";
import { useMenu } from "./useMenu";

const MODEL_COMMAND = "model";
const MODEL_DRAFT = /^\/model (\S*)$/;

interface Options {
  /** The popover's, its list's and the Skills button's cell, made by the composer (a hook can't hand refs back through render). */
  popRef: RefObject<HTMLDivElement | null>;
  listRef: RefObject<HTMLDivElement | null>;
  buttonRef: RefObject<HTMLSpanElement | null>;
  box: BoxStore;
  /** Home's box is never locked. */
  isHome: boolean;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  source: CommandSource;
  /** The owner typed: a question about the last draft no longer holds. */
  onEdit(): void;
}

/** The groups for the open list kind. */
function groupsFor(kind: MenuKind | null, draft: string, source: CommandSource): MenuGroup[] {
  if (kind === "skills") return source.groups("skills", "");
  if (kind === "slash") return source.groups("slash", draft.slice(1));
  if (kind === "models") {
    const { names, current } = source.models;
    return modelGroups(names, current, MODEL_DRAFT.exec(draft)?.[1] ?? "");
  }
  return [];
}

/** The box focused again with the caret at the end of `text` (after React has set the value). */
function focusBoxAt(box: RefObject<HTMLTextAreaElement | null>, text: string) {
  requestAnimationFrame(() => {
    box.current?.focus();
    box.current?.setSelectionRange(text.length, text.length);
  });
}

/** Everything the composer's Skills list and `/` menu need. */
export function useComposerMenu({
  box,
  isHome,
  textareaRef,
  source,
  onEdit,
  popRef,
  listRef,
  buttonRef,
}: Options) {
  const { dispatch } = useStore();
  // The composer subscribes to the box, so this is the state being rendered.
  const { draft } = box.get();
  const controls = useMenu({ pop: popRef, button: buttonRef, box: textareaRef });
  const { menu } = controls;
  const groups = groupsFor(menu.kind, draft, source);
  const keys = pickableKeys(groups);
  const selected = menu.selected && keys.includes(menu.selected) ? menu.selected : bestKey(groups);
  const total = groups.reduce((sum, group) => sum + group.items.length, 0);

  const pick = (item: MenuItem) => {
    if (isLocked(box.get(), isHome)) return;
    if (item.act) {
      controls.close();
      textareaRef.current?.focus();
      return item.act.run();
    }
    const text = item.kind === "model" ? `/model ${item.name}` : draftAfterPick(draft, item.name);
    const picked = item.row ? { row: item.row, line: source.pickedLine(item.row) } : null;
    const patch = pickPatch(box.get(), text, picked, isHome);
    if (patch) box.set(patch);
    if (item.kind === "command" && item.name === MODEL_COMMAND) controls.open("models");
    else controls.close();
    focusBoxAt(textareaRef, text);
  };

  const onChange = (text: string) => {
    const patch = editPatch(box.get(), text, isHome);
    if (!patch) return;
    box.set(patch);
    onEdit();
    if (controls.afterEdit(text).kind === "slash" && menu.kind !== "slash") source.reload();
  };

  return {
    menu,
    groups,
    selected,
    total,
    popRef,
    listRef,
    buttonRef,
    pick,
    onChange,
    toggleSkills: () => {
      if (isLocked(box.get(), isHome)) return;
      if (menu.kind === "skills") return controls.close();
      controls.open("skills");
      source.reload();
    },
    openAllSkills: () => {
      controls.close();
      dispatch({ type: "view", view: "system" });
      requestAnimationFrame(() => document.getElementById(SKILLS_SECTION_ID)?.scrollIntoView());
    },
    /** Acts on a key in the box or list; returns "send" / recall moves for the composer. */
    onKey: (event: KeyboardEvent, inList: boolean): KeyMove =>
      handleListKey(event, {
        kind: menu.kind,
        groups,
        selected,
        keys,
        inList,
        query: menu.kind === "slash" ? draft.slice(1) : "",
        select: controls.select,
        pick,
        close: controls.close,
        focusBox: () => textareaRef.current?.focus(),
      }),
    close: controls.close,
  };
}
