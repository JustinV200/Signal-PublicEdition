// The phone page's navigation: which tab shows, and Chat's message draft, so
// Reply on Home or Tasks can open Chat with the task named in the box. Each
// tab switch is a history entry, so Android's back button (or the browser's)
// goes to the previous tab before it leaves the page.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { placeOf, stateOf } from "./place";
import type { Place } from "./place";
import { replyPrefill } from "./replyPrefill";
import type { MobileTab } from "./tabs";

export interface Nav {
  tab: MobileTab;
  /** The room open on the Rooms tab; null for its list. */
  room: string | null;
  /**
   * Shows `next`, adding a history entry (nothing happens when it already shows). From a room,
   * `go("rooms")` shows the list.
   */
  go: (next: MobileTab) => void;
  /** Opens a room from the list, adding a history entry. */
  openRoom: (room: string) => void;
  /** Chat's message box text. */
  draft: string;
  setDraft: (text: string) => void;
  /** The `Re "<task>": ` Reply put in the box, or null; a draft equal to it has no answer yet. */
  starter: string | null;
  /** Opens Chat with `Re "<task>": ` typed in, and asks the box to take focus. */
  reply: (taskName: string) => void;
  /** Reply asked for focus and the message box hasn't taken it yet. */
  wantsFocus: boolean;
  /** The message box took focus. */
  focusTaken: () => void;
}

const NavContext = createContext<Nav | null>(null);

/** Follows the back button: each popped entry shows the place it was pushed with. */
function useHistoryPlace(startTab: MobileTab, setPlace: (place: Place) => void): void {
  useEffect(() => {
    history.replaceState(stateOf({ tab: startTab, room: null }), "");
    const onPop = (event: PopStateEvent) => setPlace(placeOf(event.state));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [startTab, setPlace]);
}

/** Provides the navigation to the phone page, opened on `startTab`. */
export function NavProvider({ startTab, children }: { startTab: MobileTab; children: ReactNode }) {
  const [{ tab, room }, setPlace] = useState<Place>({ tab: startTab, room: null });
  const [draft, setDraft] = useState("");
  const [starter, setStarter] = useState<string | null>(null);
  const [wantsFocus, setWantsFocus] = useState(false);
  useHistoryPlace(startTab, setPlace);

  const push = useCallback((place: Place) => {
    history.pushState(stateOf(place), "");
    setPlace(place);
  }, []);
  const go = useCallback(
    (next: MobileTab) => {
      if (next !== tab || room !== null) push({ tab: next, room: null });
    },
    [tab, room, push],
  );
  const openRoom = useCallback((id: string) => push({ tab: "rooms", room: id }), [push]);
  const reply = useCallback(
    (taskName: string) => {
      const prefill = replyPrefill(taskName);
      setDraft(prefill);
      setStarter(prefill);
      setWantsFocus(true);
      go("chat");
    },
    [go],
  );
  const focusTaken = useCallback(() => setWantsFocus(false), []);

  const value = useMemo(
    () => ({ tab, room, go, openRoom, draft, setDraft, starter, reply, wantsFocus, focusTaken }),
    [tab, room, go, openRoom, draft, starter, reply, wantsFocus, focusTaken],
  );
  return <NavContext.Provider value={value}>{children}</NavContext.Provider>;
}

/** The navigation; throws outside a `NavProvider`. */
export function useNav(): Nav {
  const value = useContext(NavContext);
  if (!value) throw new Error("useNav outside NavProvider");
  return value;
}
