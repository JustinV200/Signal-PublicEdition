// Notices that the held list changed under the pointer, so a click aimed at the old one does
// nothing.
import { useEffect, useState } from "react";

/** How long both buttons wait after the list changed. */
export const SETTLE_MS = 1_500;

/** @param list The list as one string; null when there is no card. */
export function useListChange(list: string | null): { isChanged: boolean; isSettling: boolean } {
  const [state, setState] = useState({ list, isChanged: false, isSettling: false });
  // Setting state while rendering is React's way to derive state from props.
  if (state.list !== list) {
    const isChanged = state.list !== null && list !== null;
    setState({ list, isChanged, isSettling: isChanged });
  }
  useEffect(() => {
    if (!state.isSettling) return;
    const timer = setTimeout(() => setState((s) => ({ ...s, isSettling: false })), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [state.list, state.isSettling]);
  return state;
}
