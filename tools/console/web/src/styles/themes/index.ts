// The theme list (plan D14). Every `*.css` file in this folder is a theme: it
// is loaded here (each scoped to :root[data-theme="<slug>"]), and its file name
// is its slug. A new theme is one new file here, with no edit to this one.
// The high-contrast layer, loaded beside them, applies over any theme.
import "../contrast/high-contrast.css";
// The type and layout that Nord, Tokyo Night and Midnight share.
import "./inter/layout.css";

const themeFiles = import.meta.glob("./*.css", { eager: true });

/** The default theme, and the fallback when the saved one can't be read. */
export const DEFAULT_THEME = "quiet-desk";

/** Every theme's slug, sorted, from the file names (`./quiet-desk.css` -> `quiet-desk`). */
export const THEMES: readonly string[] = Object.keys(themeFiles)
  .map((path) => path.replace(/^\.\//, "").replace(/\.css$/, ""))
  .sort();

/** A theme's name in words: `quiet-desk` -> `Quiet Desk`. */
export function themeLabel(slug: string): string {
  return slug
    .split("-")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}
