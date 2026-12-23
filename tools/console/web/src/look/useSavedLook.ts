// Re-applies the saved look each time the page signs in. The entry points
// apply it once before the first render, but that read only works with a
// session token already in the tab; a first open from a login link gets its
// token later, so the look is read again then. After that the server's state
// carries it on the PC, so an open page follows a change made elsewhere.
import { useEffect } from "react";
import type { Appearance } from "../api";
import type { Auth } from "../state";
import { applyLook, applySavedLook } from "./applyLook";

/** Mount in the page's session gate with the store's `auth` and its server state's `appearance`. */
export function useSavedLook(auth: Auth, serverLook: Appearance | null): void {
  useEffect(() => {
    if (auth === "in") void applySavedLook();
  }, [auth]);

  // By value: every state event brings a new object, and only a changed look may undo a pick being saved.
  const { theme, highContrast } = serverLook ?? {};
  useEffect(() => {
    if (theme !== undefined && highContrast !== undefined) applyLook({ theme, highContrast });
  }, [theme, highContrast]);
}
