// The one owner of what is open on the Rooms page. Module-level, so a visit to another tab
// doesn't lose the place. The place mark counts moves, so a late reply can tell the owner has
// gone elsewhere (useStillHere.ts).
import { useSyncExternalStore } from "react";
import type { NavState, Place, RoomTabId } from "./types";

let state: NavState = {
  place: null,
  lastRoom: null,
  tabs: {},
  focus: null,
  hiddenCards: new Set(),
};
let mark = 0;
let shown: string | null = null;
const listeners = new Set<() => void>();

function set(next: Partial<NavState>): void {
  state = { ...state, ...next };
  for (const listener of listeners) listener();
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};
const read = () => state;

const roomOf = (place: Place) => ("room" in place ? place.room : null);
const isSamePlace = (a: Place | null, b: Place) =>
  a !== null && a.kind === b.kind && roomOf(a) === roomOf(b);

export function useNav(): NavState {
  return useSyncExternalStore(subscribe, read, read);
}

/** The place the owner opened; null for the default. */
export function currentPlace(): Place | null {
  return state.place;
}

/** Goes up each time the open place changes. */
export function placeMark(): number {
  return mark;
}

/**
 * Sets the open place along with `extra`. Only a change of place counts as a move, and it drops
 * a focus nobody took.
 */
function move(place: Place | null, extra: Partial<NavState> = {}): void {
  const isMove = place === null ? state.place !== null : !isSamePlace(state.place, place);
  if (isMove) mark += 1;
  set({ ...(isMove && { place, focus: null }), ...extra });
}

/** Opens `place`; nothing happens when the same kind and room is already open. */
export function openPlace(place: Place): void {
  if (!isSamePlace(state.place, place)) move(place);
}

/** Back from a pane. With no room to go back to, nothing opens: the owner chooses. */
export function closePlace(): void {
  if (state.place !== null) move(state.lastRoom === null ? { kind: "none" } : null);
}

/** Closes a room that left this PC: nothing opens in its place until the owner opens one. */
export function closeRoomForGood(room: string): void {
  const lastRoom = state.lastRoom === room ? null : state.lastRoom;
  move({ kind: "none" }, { lastRoom });
}

/** Opens a room, on a tab and with a control to focus when they're given. */
export function openRoom(room: string, options: { tab?: RoomTabId; focus?: string } = {}): void {
  const { tab, focus } = options;
  move(
    { kind: "room", room },
    {
      tabs: tab ? { ...state.tabs, [room]: tab } : state.tabs,
      focus: focus ? { room, target: focus } : null,
    },
  );
}

/** As openRoom, from inside the room: a new tab in the room on screen isn't a move. */
export function openTab(room: string, tab: RoomTabId, focus?: string): void {
  openRoom(room, { tab, focus });
}

/** True once for a focus asked for by openRoom or openTab. */
export function takeFocus(room: string, target: string): boolean {
  if (state.focus?.room !== room || state.focus.target !== target) return false;
  set({ focus: null });
  return true;
}

export function hideCard(key: string): void {
  set({ hiddenCards: new Set([...state.hiddenCards, key]) });
}

export function showCard(key: string): void {
  set({ hiddenCards: new Set([...state.hiddenCards].filter((held) => held !== key)) });
}

/** The room on screen now; null when none is, or the page is closed. */
export function shownRoom(): string | null {
  return shown;
}

/** The room pane says which room it shows; null as it closes. */
export function noteShown(room: string | null): void {
  shown = room;
  if (room === null) return;
  // A room on screen counts as open, chosen or not: the default never swaps it for another
  // (someone may be about to type into it). Not a move.
  if (state.place === null) set({ place: { kind: "room", room }, lastRoom: room });
  else if (room !== state.lastRoom) set({ lastRoom: room });
}
