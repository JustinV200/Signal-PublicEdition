// The "move" half of the late-reply rule: a reply may open something only if the component
// that asked is still there and the owner hasn't gone anywhere since the click.
import { useCallback, useEffect, useRef } from "react";
import { placeMark } from "./navStore";

export function isStillHere(isMounted: boolean, noted: number, current: number): boolean {
  return isMounted && noted === current;
}

/** Call the result at the click; call what that returns after the reply. */
export function useStillHere(): () => () => boolean {
  const isMounted = useRef(true);
  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);
  return useCallback(() => {
    const noted = placeMark();
    return () => isStillHere(isMounted.current, noted, placeMark());
  }, []);
}
