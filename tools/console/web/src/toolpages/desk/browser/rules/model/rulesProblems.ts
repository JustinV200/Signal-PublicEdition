// The page's quick checks on an entry before it goes in the draft, in the tool's own words. They
// mirror the tool's rules for the common slips (a URL where a site goes); the tool still judges
// every save, including a pattern's safety, so a miss here is only a late refusal.
const MAX_PATTERN_CHARS = 200;
const MAX_PATTERNS = 20;
const WILDCARD_LEAD = "*.";
const NOT_A_HOST_CHARS = /[*:/@[\]\s]/;
const ASCII_HOST = /^[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?(\.[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?)*$/;
const ORIGIN = /^https?:\/\/[^/?#@\s]+\/?$/;
const MAX_ASCII_CODE = 127;
const DUPLICATE_WORDS = "already in the list";

const hasNonAscii = (text: string): boolean =>
  [...text].some((char) => char.charCodeAt(0) > MAX_ASCII_CODE);

/** A site as the tool stores it: trimmed and lower-case. */
export const canonicalHost = (text: string): string => text.trim().toLowerCase();

/** A chat site's address as the tool stores it: `scheme://host[:port]`, no trailing slash. */
export const canonicalOrigin = (text: string): string => canonicalHost(text).replace(/\/$/, "");

/** Words for a site that can't go in, or null. */
export function hostPatternProblem(text: string, existing: readonly string[]): string | null {
  const host = canonicalHost(text);
  const rest = host.startsWith(WILDCARD_LEAD) ? host.slice(WILDCARD_LEAD.length) : host;
  const isBad =
    rest === "" || NOT_A_HOST_CHARS.test(rest) || (!hasNonAscii(rest) && !ASCII_HOST.test(rest));
  if (isBad) {
    return `"${text.trim()}" isn't a site: use example.com or *.example.com (no https://, path or port)`;
  }
  return existing.includes(host) ? DUPLICATE_WORDS : null;
}

/** Words for a trusted chat address that can't go in, or null. */
export function originProblem(text: string, existing: readonly string[]): string | null {
  const origin = canonicalOrigin(text);
  if (!ORIGIN.test(canonicalHost(text))) {
    return `"${text.trim()}" isn't a site address: use https://chat.example.com (no path)`;
  }
  return existing.includes(origin) ? DUPLICATE_WORDS : null;
}

/** Words for an ask pattern that fails the length rules, or null (the tool checks the rest). */
export function patternLengthProblem(text: string, existing: readonly string[]): string | null {
  if (text.trim() === "") return "type a pattern first";
  if (text.length > MAX_PATTERN_CHARS)
    return `a pattern can be at most ${MAX_PATTERN_CHARS} characters`;
  if (existing.includes(text)) return DUPLICATE_WORDS;
  return existing.length >= MAX_PATTERNS ? `at most ${MAX_PATTERNS} patterns` : null;
}
