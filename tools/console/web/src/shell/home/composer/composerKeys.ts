// What a key does in the composer, as a pure table: the textarea's keys (Enter
// sends, Up / Down recall) and, while a list is open, the list's (Up / Down move,
// Enter picks, Esc closes, a letter jumps in the Skills listbox).

export type KeyMove =
  | "send"
  | "recallOlder"
  | "recallNewer"
  | "menuNext"
  | "menuPrev"
  | "menuPick"
  | "menuClose"
  | { jump: string }
  | null;

export interface KeyContext {
  key: string;
  shiftKey: boolean;
  /** An input method (IME) is composing: Enter there confirms the text, not the message. */
  isComposing: boolean;
  menuOpen: boolean;
  /** The key went to the Skills listbox, not the textarea. */
  inList: boolean;
}

const JUMP_KEY = /^[a-z0-9]$/i;

/** The keys while a list is open. */
function menuKey({ key, shiftKey, inList }: KeyContext): KeyMove {
  if (key === "ArrowDown") return "menuNext";
  if (key === "ArrowUp") return "menuPrev";
  if (key === "Enter" && !shiftKey) return "menuPick";
  if (key === "Escape") return "menuClose";
  // Tab moves focus on; the list only closes behind it.
  if (key === "Tab") return inList ? "menuClose" : null;
  return inList && JUMP_KEY.test(key) ? { jump: key } : null;
}

/** What a key does in the composer; null leaves it to the browser. */
export function composerKey(context: KeyContext): KeyMove {
  if (context.isComposing || context.key === "Process") return null;
  if (context.menuOpen) return menuKey(context);
  if (context.key === "Enter" && !context.shiftKey) return "send";
  if (context.key === "ArrowUp") return "recallOlder";
  if (context.key === "ArrowDown") return "recallNewer";
  return null;
}
