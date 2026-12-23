// A model's tier against the ceiling, the same rules as the Python readers' model_ceiling.py
// (refdocs/model-ranking.md's fixed order: haiku < sonnet < opus < fable). Pure.

export const TIERS: Readonly<Record<string, number>> = { haiku: 1, sonnet: 2, opus: 3, fable: 4 };
/** Matched as substrings, so `opus[1m]`, `opusplan` and `claude-opus-5-5` are all opus; mythos sits with fable. */
const FAMILY_TIERS: ReadonlyArray<readonly [string, number]> = [
  ["haiku", 1],
  ["sonnet", 2],
  ["opus", 3],
  ["fable", 4],
  ["mythos", 4],
];
/** `best` and an unknown name could be the strongest model. */
const TOP_TIER = 4;
const DEFAULT_MODEL = "default";

/** 1 (Haiku) to 4 (Fable); the top tier for `default`, `best` or a name it doesn't know. */
export function modelTier(name: string | null): number {
  const lower = (name ?? "").trim().toLowerCase();
  return FAMILY_TIERS.find(([family]) => lower.includes(family))?.[1] ?? TOP_TIER;
}

/**
 * Whether `name` is over the ceiling. `default` never is: it runs at the ceiling model
 * (the readers cap it, they don't refuse it).
 */
export function isAboveCeiling(name: string | null, ceiling: string | null): boolean {
  if (ceiling === null || name === null || name === DEFAULT_MODEL) return false;
  return modelTier(name) > (TIERS[ceiling] ?? TOP_TIER);
}
