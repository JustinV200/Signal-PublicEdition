// Test helpers for the token test: read custom properties out of the theme
// CSS as text, resolve var() chains, and measure WCAG contrast. Only the
// shapes the style files use are handled: rules one level inside @layer or
// @supports (each read as its own block), @media blocks skipped, and hex
// colours.

export type Tokens = Map<string, string>;

const COMMENT = /\/\*[\s\S]*?\*\//g;
// An @media block with one level of rules inside: a breakpoint's values aren't the base set.
const MEDIA_BLOCK = /@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}/g;
const RULE = /([^{}]+)\{([^{}]*)\}/g;
const DECLARATION = /(--[\w-]+)\s*:\s*([^;]+)/g;
const VAR_REF = /var\(\s*(--[\w-]+)\s*(?:,\s*([^)]*))?\)/;
const MAX_VAR_DEPTH = 10;

/** The names in tokens.css's `@property` list: the contract. */
export function contractNames(tokensCss: string): string[] {
  return [...tokensCss.replace(COMMENT, "").matchAll(/@property\s+(--[\w-]+)/g)].map((m) => m[1]);
}

/** One rule's selector and the custom properties it sets. */
export interface TokenBlock {
  selector: string;
  tokens: Tokens;
}

/** Each rule whose selector passes `matches`, in file order (a nested rule is its own block). */
export function blocksWhere(css: string, matches: (selector: string) => boolean): TokenBlock[] {
  const flat = css.replace(COMMENT, "").replace(MEDIA_BLOCK, "");
  return [...flat.matchAll(RULE)]
    .map(([, selector, body]) => ({
      selector: selector.trim(),
      tokens: new Map(
        [...body.matchAll(DECLARATION)].map(([, name, value]) => [name, value.trim()]),
      ),
    }))
    .filter((block) => matches(block.selector));
}

/** Every custom property set by rules whose selector passes `matches`, later rules winning. */
export function tokensWhere(css: string, matches: (selector: string) => boolean): Tokens {
  const tokens: Tokens = new Map();
  for (const block of blocksWhere(css, matches)) {
    for (const [name, value] of block.tokens) tokens.set(name, value);
  }
  return tokens;
}

/** `value` with every var() replaced from `tokens` (its fallback when unset). */
export function resolve(tokens: Tokens, value: string, depth = 0): string {
  const match = VAR_REF.exec(value);
  if (!match || depth > MAX_VAR_DEPTH) return value;
  const replacement = tokens.get(match[1]) ?? match[2] ?? "";
  return resolve(tokens, value.replace(match[0], replacement), depth + 1);
}

/** `tokens` with every value resolved against the map itself, as an element computes them. */
export function resolveAll(tokens: Tokens): Tokens {
  return new Map([...tokens].map(([name, value]) => [name, resolve(tokens, value)]));
}

/** WCAG relative luminance of `#rgb` or `#rrggbb`; throws on anything else. */
function luminance(hex: string): number {
  const digits = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(hex.trim())?.[1];
  if (!digits) throw new Error(`not a hex colour: ${hex}`);
  const full = digits.length === 3 ? [...digits].map((d) => d + d).join("") : digits;
  const [r, g, b] = [0, 2, 4].map((i) => {
    const channel = parseInt(full.slice(i, i + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** The WCAG contrast ratio of two hex colours (1 to 21). */
export function contrastRatio(foreground: string, background: string): number {
  const [light, dark] = [luminance(foreground), luminance(background)].sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}
