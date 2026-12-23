// A pick in Settings > Appearance (desktop) or the phone's Look block: the
// new look shows at once (the live preview), then is saved through
// POST /api/settings/appearance, so it survives a reload. If the save fails,
// the saved look is read again (it may have changed elsewhere meanwhile), so
// the page never shows a look the next load wouldn't.
import { saveAppearance } from "../api";
import type { Appearance } from "../api";
import { applyLook, applySavedLook } from "./applyLook";
import type { LookRoot } from "./applyLook";

/** What a pick needs besides the looks; the real save and <html> by default. */
export interface ChooseLookDeps {
  save?: (look: Appearance) => Promise<Appearance>;
  read?: () => Promise<Appearance>;
  root?: LookRoot;
}

/**
 * Shows `next` now, then saves it.
 *
 * @param next The look picked.
 * @param previous The look shown before the pick, put back if the save fails and the saved
 *   one can't be read.
 * @param deps The save, the read and the root; the appearance API and <html> by default.
 * @returns The look the server saved (and now shown).
 * @throws The save's error, after showing the saved look.
 */
export async function chooseLook(
  next: Appearance,
  previous: Appearance,
  { save = saveAppearance, read, root = document.documentElement }: ChooseLookDeps = {},
): Promise<Appearance> {
  applyLook(next, root);
  try {
    const saved = await save(next);
    applyLook(saved, root);
    return saved;
  } catch (error) {
    applyLook(previous, root);
    await applySavedLook(read, root);
    throw error;
  }
}
