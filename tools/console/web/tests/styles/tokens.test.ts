// Every theme the glob finds, with High contrast off and on: each contract
// token (tokens.css, or its default there) is defined, and each text colour
// reaches 4.5:1 on the surfaces it sits on, 7:1 with High contrast, measured
// at :root and in every block that re-scopes the tokens (Signal Box's chrome). A new theme file is picked up
// with no edit here; styles/README.md lists the pairs.
import { readdirSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { THEMES } from "../../src/styles/themes";
import {
  blocksWhere,
  contractNames,
  contrastRatio,
  resolve,
  resolveAll,
  tokensWhere,
} from "./cssTokens";
import type { Tokens } from "./cssTokens";

// Read from disk: Vitest hands CSS imports over empty, even with `?raw`.
const STYLES = new URL("../../src/styles/", import.meta.url);
const readStyle = (path: string) => readFileSync(new URL(path, STYLES), "utf-8");
const tokensCss = readStyle("tokens.css");
const highContrastCss = readStyle("contrast/high-contrast.css");
const interLayoutCss = readStyle("themes/inter/layout.css"); // shared by the three Inter themes
const themeFiles = readdirSync(new URL("themes/", STYLES)).filter((name) => name.endsWith(".css"));
const themeCss: Record<string, string> = Object.fromEntries(
  themeFiles.map((name) => [name.replace(/\.css$/, ""), readStyle(`themes/${name}`)]),
);

const NORMAL_MIN = 4.5;
const HIGH_MIN = 7;
const TEXTS = ["--fg", "--fg-2", "--fg-3", "--accent", "--ok", "--warn", "--error"];
// Selected text keeps its colour, so every text colour is a pair on --selection too.
const SURFACES = ["--bg", "--bg-2", "--bg-3", "--selection"];
const PAIRS: [string, string][] = [
  ...TEXTS.flatMap((text) => SURFACES.map((surface): [string, string] => [text, surface])),
  ["--attn-ink", "--attn-fill"],
  ["--accent-ink", "--accent"],
  ["--fg", "--accent-soft"],
];
// A High contrast selector, but not one that only applies without it (`:not([data-contrast="high"])`).
const HIGH = /(?<!:not\()\[data-contrast="high"\]/;

/** The tokens every element starts from: the defaults in tokens.css, the theme's
 * :root rules, then the High contrast layer and the theme's own refinements when
 * `high`, resolved as :root computes them. */
function rootTokens(slug: string, high: boolean): Tokens {
  const root = `:root[data-theme="${slug}"]`;
  const layers = [
    tokensWhere(tokensCss, (s) => s === ":root"),
    tokensWhere(interLayoutCss, (s) => s.includes(`[data-theme="${slug}"]`)),
    tokensWhere(themeCss[slug], (s) => s === root),
  ];
  if (high) {
    layers.push(
      tokensWhere(highContrastCss, (s) => HIGH.test(s) && !s.includes("data-theme")),
      tokensWhere(themeCss[slug], (s) => s === `${root}[data-contrast="high"]`),
    );
  }
  const tokens: Tokens = new Map();
  for (const layer of layers) for (const [name, value] of layer) tokens.set(name, value);
  return resolveAll(tokens);
}

/** Each re-scoped block (a theme's tokens set again on some elements, like Signal
 * Box's navy chrome) on top of the root's, its High contrast version merged in when
 * `high`. The root itself is the first entry. */
function measuredBlocks(slug: string, high: boolean): { where: string; tokens: Tokens }[] {
  const root = rootTokens(slug, high);
  const isRoot = (s: string) => s.replace(HIGH, "") === `:root[data-theme="${slug}"]`;
  const scoped = blocksWhere(
    themeCss[slug],
    (s) => s.includes(`[data-theme="${slug}"]`) && !isRoot(s) && (high || !HIGH.test(s)),
  ).filter((block) => block.tokens.size > 0);
  const merged = new Map<string, Tokens>();
  for (const { selector, tokens } of scoped) {
    const where = selector.replace(HIGH, "");
    merged.set(where, new Map([...(merged.get(where) ?? root), ...tokens]));
  }
  return [
    { where: ":root", tokens: root },
    ...[...merged].map(([where, tokens]) => ({ where, tokens })),
  ];
}

describe("theme tokens", () => {
  it("finds every theme file through the page's glob", () => {
    expect(Object.keys(themeCss).sort()).toEqual([...THEMES]);
  });

  it.each(THEMES.flatMap((slug) => [[slug, false] as const, [slug, true] as const]))(
    "%s, high contrast %s: complete and readable",
    (slug, high) => {
      const blocks = measuredBlocks(slug, high);
      expect(contractNames(tokensCss).filter((name) => !blocks[0].tokens.has(name))).toEqual([]);

      const min = high ? HIGH_MIN : NORMAL_MIN;
      const failing = blocks.flatMap(({ where, tokens }) =>
        PAIRS.map(([text, surface]) => {
          const ratio = contrastRatio(
            resolve(tokens, `var(${text})`),
            resolve(tokens, `var(${surface})`),
          );
          return { pair: `${text} on ${surface} (${where})`, ratio: Number(ratio.toFixed(2)) };
        }).filter(({ ratio }) => ratio < min),
      );
      expect(failing).toEqual([]);
    },
  );
});
