// A room's draft in the phone's own storage, because Android can drop the page at any moment.
// The one place a draft is written to disk. Every call is guarded: storage can be blocked or
// full, and then the draft lives in memory only.

const PREFIX = "signal.phone.roomDraft.";

export interface SavedDraft {
  text: string;
  /** It was on its way, or may have gone out: nobody knows. */
  wasSending: boolean;
}

/** The saved draft of `room`; null when there is none or it can't be read. */
export function loadDraft(room: string): SavedDraft | null {
  try {
    const saved = JSON.parse(localStorage.getItem(PREFIX + room) ?? "null") as SavedDraft | null;
    if (typeof saved?.text !== "string") return null;
    return { text: saved.text, wasSending: saved.wasSending === true };
  } catch {
    return null;
  }
}

/** Saves `draft`; an empty one that isn't on its way is removed. */
export function saveDraft(room: string, draft: SavedDraft): void {
  try {
    if (!draft.text && !draft.wasSending) localStorage.removeItem(PREFIX + room);
    else localStorage.setItem(PREFIX + room, JSON.stringify(draft));
  } catch {
    // Kept in memory only.
  }
}
