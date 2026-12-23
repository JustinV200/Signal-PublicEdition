// Applying the saved look (plan D14): the theme and High contrast switch from
// GET /api/settings/appearance, set as data-theme and data-contrast on <html>,
// where the theme files and the high-contrast layer match them. The API is
// the one source: nothing is kept in localStorage. When it can't be read (no
// session yet, the server down, a bad reply) the page keeps the look its HTML
// came with: the console server writes the saved one into <html> as it serves
// the page (so the first paint doesn't flash), and the build's own is Quiet
// Desk with High contrast off.
import { getAppearance } from "../api";
import type { Appearance } from "../api";
import { DEFAULT_THEME, THEMES } from "../styles/themes";

/** The element the look is set on; <html> on the page. */
export type LookRoot = Pick<HTMLElement, "dataset">;

/**
 * Sets the look on `root`. A theme this build doesn't have reads as the default.
 *
 * @param look The theme slug and whether High contrast is on.
 * @param root Where to set it; the page's <html> by default.
 */
export function applyLook(look: Appearance, root: LookRoot = document.documentElement): void {
  root.dataset.theme = THEMES.includes(look.theme) ? look.theme : DEFAULT_THEME;
  root.dataset.contrast = look.highContrast ? "high" : "off";
}

/** The look on `root` now (what applyLook last set, or the page's HTML), for the switcher's first render. */
export function shownLook(root: LookRoot = document.documentElement): Appearance {
  return { theme: root.dataset.theme ?? "", highContrast: root.dataset.contrast === "high" };
}

/**
 * Reads the saved look and applies it, or keeps the page's own when it can't be read
 * (a theme this build doesn't have, or none, reads as the default).
 *
 * @param fetchLook The read; the appearance API by default.
 * @param root Where to set it; the page's <html> by default.
 * @returns The look now applied.
 */
export async function applySavedLook(
  fetchLook: () => Promise<Appearance> = getAppearance,
  root: LookRoot = document.documentElement,
): Promise<Appearance> {
  let look: Appearance;
  try {
    look = await fetchLook();
  } catch (error) {
    // Expected before sign-in (401) and while the server is down: the page's own look stays.
    console.info("saved look unavailable, keeping the page's:", error);
    look = shownLook(root);
  }
  applyLook(look, root);
  return look;
}
