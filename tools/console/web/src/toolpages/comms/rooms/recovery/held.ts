// The recovery codes only this page holds, and which code the pane shows. A code is a secret:
// this window's memory and the screen, never storage, a URL, a log or an error.
import { createHeldStore } from "../../../../rooms";

export interface GivenCode {
  room: string;
  name: string;
  /** May be "". */
  code: string;
  key: string | null;
}

export interface HeldCode {
  room: string;
  name: string;
  code: string;
}

/** A code on screen, with the key that came with it (null: nothing to tell the daemon). */
export interface ShownCode {
  code: string;
  key: string | null;
}

const store = createHeldStore<HeldCode>();

const warnOfClose = (event: Event) => event.preventDefault();

/** The browser asks before closing exactly while a code exists nowhere but here. */
function syncCloseWarning(): void {
  if (store.keys().length > 0) globalThis.addEventListener?.("beforeunload", warnOfClose);
  else globalThis.removeEventListener?.("beforeunload", warnOfClose);
}

/**
 * Call with every code a write returns. An empty code does nothing. Any other ends the room's
 * held code (it is dead), and is held only when `key` is null: with a key the daemon keeps it.
 */
export function holdRecoveryCode({ room, name, code, key }: GivenCode): void {
  if (!code) return;
  if (key === null) store.set(room, { room, name, code });
  else store.clear(room);
  syncCloseWarning();
}

/** The owner said Done. Only when `code` is the one held now. */
export function releaseRecoveryCode(room: string, code: string): void {
  if (store.get(room)?.code !== code) return;
  store.clear(room);
  syncCloseWarning();
}

export const heldCodeOf = (room: string): HeldCode | null => store.get(room);
export const useHeldCode = (room: string): HeldCode | null => store.use(room);
/** The rooms with a held code, for the list's note. */
export const useHeldRooms = (): readonly string[] => store.useKeys();

/** What the room's head says about a waiting code: not read yet, or unreadable. */
export type HeadSays = "waiting" | "none" | "pending" | "unread";

/** How the pane starts. A held code waits for the head, since a newer one may be waiting. */
export function firstStep(isHeld: boolean, head: HeadSays): "wait" | "read" | "held" {
  if (!isHeld) return "read";
  if (head === "pending") return "wait";
  return head === "waiting" ? "read" : "held";
}

/** The code to show after a read (null: it brought none, or failed); null when there is none. */
export function codeAfterRead(read: ShownCode | null, held: HeldCode | null): ShownCode | null {
  if (read) return read;
  return held ? { code: held.code, key: null } : null;
}
