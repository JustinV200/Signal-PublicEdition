// Drift guard: the switcher's light/dark words match each theme file's `color-scheme`.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { THEME_SCHEMES, themeWords } from "../../src/look/themeSchemes";
import { THEMES } from "../../src/styles/themes";

describe("THEME_SCHEMES", () => {
  it("matches every theme's color-scheme", () => {
    for (const slug of THEMES) {
      const css = readFileSync(
        new URL(`../../src/styles/themes/${slug}.css`, import.meta.url),
        "utf-8",
      );
      expect([slug, THEME_SCHEMES[slug]]).toEqual([
        slug,
        /color-scheme:\s*(light|dark)/.exec(css)?.[1],
      ]);
    }
  });

  it("words a theme with its scheme", () => {
    expect(themeWords("night-glass", "Night Glass")).toBe("Night Glass · dark");
  });
});
