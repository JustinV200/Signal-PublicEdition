// Whether the list and the place take turns (one pane) instead of standing side by side.
import { useMediaQuery } from "../../../../ui";

export function useIsStacked(): boolean {
  return useMediaQuery("(max-width: 859.98px)");
}
