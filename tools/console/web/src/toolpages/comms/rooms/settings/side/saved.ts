// Says the side Settings saved the relays, so the room's Relays line reads them again.
import { createHeldStore } from "../../../../../rooms";

/** The id of the Relays heading, where the room's `Change` goes. */
export const RELAYS_ID = "rooms-relays";

const saves = createHeldStore<number>();
const KEY = "relays";

export const noteRelaysSaved = () => saves.set(KEY, (saves.get(KEY) ?? 0) + 1);

/** Goes up after each save. */
export const useRelaysSaves = (): number => saves.use(KEY) ?? 0;
