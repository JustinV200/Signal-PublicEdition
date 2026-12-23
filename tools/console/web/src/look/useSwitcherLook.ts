// The look the switcher shows. It starts from what <html> shows, but on a
// first open from a login link that can still be the pre-sign-in default:
// useSavedLook's read lands after Settings mounts. So it also reads the saved
// look once; a pick made before that read answers wins over it. A change made
// elsewhere while the switcher is open arrives in the server's state.
import { useEffect, useRef, useState } from "react";
import { getAppearance } from "../api";
import type { Appearance } from "../api";
import { shownLook } from "./applyLook";

/**
 * The switcher's look and its setter.
 *
 * @param serverLook The server state's `appearance`.
 * @returns The look to show, and a setter for picks (after which the saved read is ignored).
 */
export function useSwitcherLook(
  serverLook: Appearance | null,
): [Appearance, (look: Appearance) => void] {
  const [look, setLook] = useState<Appearance>(() => shownLook());
  const hasPicked = useRef(false);

  useEffect(() => {
    let isMounted = true;
    getAppearance()
      .then((saved) => {
        if (isMounted && !hasPicked.current) setLook(saved);
      })
      .catch((error: unknown) => {
        // The page's own look stays shown; a pick still saves (or says why it can't).
        console.info("saved look unavailable, the switcher shows the page's:", error);
      });
    return () => {
      isMounted = false;
    };
  }, []);

  // By value, like useSavedLook: a state event with the same look never undoes a pick.
  const [heard, setHeard] = useState(serverLook);
  if (serverLook && !isSameLook(serverLook, heard)) {
    setHeard(serverLook);
    setLook(serverLook);
  }

  const setPicked = (next: Appearance) => {
    hasPicked.current = true;
    setLook(next);
  };
  return [look, setPicked];
}

function isSameLook(look: Appearance, other: Appearance | null): boolean {
  return look.theme === other?.theme && look.highContrast === other.highContrast;
}
