// What was typed into New room. It outlives the pane, so leaving the page loses nothing;
// Cancel clears it, and a made room clears the draft it was made from.
import type { RoomMode } from "../../../../api/rooms";
import { createHeldStore } from "../../../../rooms";
import type { EmailDraft } from "../shared";

export interface CreateDraft {
  name: string;
  mode: RoomMode;
  /** Null until touched: the remembered address shows. */
  email: EmailDraft | null;
}

const EMPTY: CreateDraft = { name: "", mode: "read_only_agent", email: null };
const KEY = "create";
const store = createHeldStore<CreateDraft>();

/** Every change makes a new object, so a draft can be told from a later one. */
export const changeCreateDraft = (over: Partial<CreateDraft>): void =>
  store.set(KEY, { ...(store.get(KEY) ?? EMPTY), ...over });

export function useCreateDraft(): [CreateDraft, (over: Partial<CreateDraft>) => void] {
  return [store.use(KEY) ?? EMPTY, changeCreateDraft];
}

export const createDraftNow = (): CreateDraft | null => store.get(KEY);
export const clearCreateDraft = (): void => store.clear(KEY);

/** After a room is made: anything typed since `sent` stays. */
export function clearSentDraft(sent: CreateDraft): void {
  if (store.get(KEY) === sent) clearCreateDraft();
}
