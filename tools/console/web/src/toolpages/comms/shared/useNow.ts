// The current time for the comms pages' "today" words, refreshed every half minute: a row's
// `now`, `ended` and `Mon 14:02` must not wait for the next 10 s poll to turn over at
// midnight, and a component must not read the clock itself while rendering.
import { useTicker } from "../../../time";

const REFRESH_MS = 30_000;

/** Epoch ms of now, refreshed every 30 s. */
export function useNow(): number {
  return useTicker(REFRESH_MS);
}
