// Whether the Needs you list is hidden. The owner's Hide is kept in localStorage and read once on
// mount; a temporary fold (another agent than Main is shown) starts hidden and is never written.
import { useState } from "react";

const KEY = "signal.needsYou.hidden";
const HIDDEN = "1";

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === HIDDEN;
  } catch {
    // Storage blocked: the list just shows.
    return false;
  }
}

/**
 * `[isHidden, setHidden]`; setting writes localStorage ("1", or removes the key).
 * @param isTemporary Start hidden and keep every change in state only (no storage).
 */
export function useHidden(isTemporary = false): [boolean, (hidden: boolean) => void] {
  const [isHidden, setIsHidden] = useState(isTemporary || read());
  const set = (hidden: boolean) => {
    setIsHidden(hidden);
    if (isTemporary) return;
    try {
      if (hidden) localStorage.setItem(KEY, HIDDEN);
      else localStorage.removeItem(KEY);
    } catch {
      // Not kept past this page; nothing else to do.
    }
  };
  return [isHidden, set];
}
