// Each room's box on the phone: its text, whether it is on its way and what the last send said.
// Held outside React, so leaving the room or tab mid-send neither loses the text nor allows a
// second send, and saved (savedDraft.ts) so a dropped page loses nothing. One press is one POST;
// nothing here ever sends by itself.
import { UnauthorizedError } from "../../api/client";
import { sendChat } from "../../api/rooms";
import { createHeldStore, refreshThread, settle, tooLongWords, UNSURE_WORDS } from "../../rooms";
import { loadDraft, saveDraft } from "./savedDraft";

export interface RoomDraft {
  text: string;
  isSending: boolean;
  /** Why it is still in the box; null when there is nothing to say. */
  words: string | null;
}

const SIGNED_OUT = "Not sent: sign in again.";

const held = createHeldStore<RoomDraft>();

/** What a page that has just loaded knows: a send it never heard the end of may have gone. */
function fromSaved(room: string): RoomDraft {
  const saved = loadDraft(room);
  const words = saved?.wasSending ? UNSURE_WORDS : null;
  return { text: saved?.text ?? "", isSending: false, words };
}

/** The box of `room` as it is now. */
export const draftOf = (room: string): RoomDraft => held.get(room) ?? fromSaved(room);

/** The box of `room`, redrawing when it changes. */
export function useRoomDraft(room: string): RoomDraft {
  return held.use(room) ?? fromSaved(room);
}

function put(room: string, draft: RoomDraft): void {
  const wasSending = draft.isSending || draft.words === UNSURE_WORDS;
  saveDraft(room, { text: draft.text, wasSending });
  held.set(room, draft);
}

/** Typing. Nothing changes while the box is on its way. */
export function editDraft(room: string, text: string): void {
  if (!draftOf(room).isSending) put(room, { text, isSending: false, words: null });
}

/** One POST; what to say if the text stays, or null when it went. */
async function post(room: string, sent: string): Promise<string | null> {
  try {
    const outcome = await settle(() => sendChat(room, sent));
    return outcome.kind === "sent" ? null : outcome.words;
  } catch (failure) {
    // The guard answers 401 before anything runs, so nothing went out.
    if (failure instanceof UnauthorizedError) return SIGNED_OUT;
    return `Not sent: ${failure instanceof Error ? failure.message : String(failure)}`;
  }
}

/** Empties the box only if it still holds what was sent. */
function finish(room: string, sent: string, words: string | null): void {
  const { text } = draftOf(room);
  const isSentText = words === null && text.trim() === sent;
  put(room, { text: isSentText ? "" : text, isSending: false, words });
}

/**
 * Sends what `room`'s box holds, unless it is empty or already on its way.
 *
 * @returns "signedOut" when the page's session has ended.
 */
export async function sendRoom(room: string): Promise<"signedOut" | null> {
  const { text, isSending, words: before } = draftOf(room);
  const sent = text.trim();
  if (isSending || !sent) return null;
  const tooLong = tooLongWords(sent);
  if (tooLong) {
    put(room, { text, isSending: false, words: tooLong });
    return null;
  }
  // Saved as on its way before the POST starts.
  put(room, { text, isSending: true, words: null });
  let words: string | null = UNSURE_WORDS;
  try {
    words = await post(room, sent);
  } finally {
    // An earlier press may have gone out: a later one that didn't can't say otherwise.
    const isStillUnsure = words !== null && before === UNSURE_WORDS;
    // Every ending unlocks the box.
    finish(room, sent, isStillUnsure ? UNSURE_WORDS : words);
    // So an unsure send can be checked at once.
    refreshThread(room, "chat");
  }
  return words === SIGNED_OUT ? "signedOut" : null;
}
