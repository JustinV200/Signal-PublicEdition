// One list's row order (a tree group, the room list), held while the owner is using it
// (useIsHeld): the shown order stays, removed rows go at once, new rows join at the end. When
// the hold lets go the daemon's order applies. Each list holds on its own.
import { useState } from "react";
import { steadyOrder } from "./steadyOrder";

const sameIds = (a: readonly string[], b: readonly string[]) =>
  a.length === b.length && a.every((id, index) => id === b[index]);

/**
 * @param nextIds The group's ids in the daemon's order.
 * @param isHeld Whether the tree is held.
 * @returns The ids to draw, in order.
 */
export function useSteadyOrder(nextIds: readonly string[], isHeld: boolean): readonly string[] {
  const [shown, setShown] = useState<readonly string[]>(nextIds);
  const result = isHeld ? steadyOrder(shown, nextIds) : nextIds;
  // Setting state while rendering is React's way to derive state from props: it re-renders once.
  if (!sameIds(result, shown)) setShown(result);
  return result;
}
