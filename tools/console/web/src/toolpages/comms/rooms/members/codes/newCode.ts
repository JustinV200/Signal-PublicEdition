// The code just made, per room, until Done: it shows in full only once, so it outlives a tab
// switch. In this window's memory only.
import type { NewCode } from "../../../../../api/rooms";
import { createHeldStore } from "../../../../../rooms";

export const newCodes = createHeldStore<NewCode>();
