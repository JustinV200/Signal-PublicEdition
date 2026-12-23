// Whether each theme is light or dark, for the switcher's words (NU-06). Each theme's CSS sets
// `color-scheme`; this mirrors it by hand because the theme glob loads styles, not text.
// shortcut: a new theme shows no word until it's added here; tests/look/themeSchemes.test.ts fails first.
export const THEME_SCHEMES: Readonly<Record<string, "light" | "dark">> = {
  "flight-deck": "dark",
  midnight: "dark",
  "night-glass": "dark",
  nord: "dark",
  paper: "light",
  "quiet-desk": "light",
  "signal-box": "light",
  "sticker-sheet": "light",
  "tokyo-night": "dark",
};

/** `Night Glass · dark`; just the name for a theme not listed. */
export function themeWords(slug: string, label: string): string {
  const scheme = THEME_SCHEMES[slug];
  return scheme ? `${label} · ${scheme}` : label;
}
