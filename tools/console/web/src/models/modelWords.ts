// The words of Main's picks and the ceiling, and one line per Claude model. Pure, so they are
// easy to test. A pick is always named in words, never shown by colour alone.

/** The server's word for a settings value it can't vouch for. */
export const UNRECOGNISED = "unrecognised";

/** The pickers' placeholder while settings.local.json can't be read (never "use my user settings"). */
export const UNREADABLE_LABEL = "can't read settings";
export const UNREADABLE_REASON = "settings.local.json can't be read, so it can't be changed here";

/** The "" option of every per-tool model list: name no model, Claude Code picks. */
export const USE_DEFAULT_LABEL = "Use the default";

/** The ceiling row ("Highest model agents may use") and the main model's recommendation. */
export const NO_LIMIT_LABEL = "no limit";
export const CEILING_LABEL = "Highest model agents may use";
export const CEILING_NOTE =
  "Every Signal agent and tool run is capped at this from its next start; a subagent above it is refused. Local models aren't capped.";
export const CEILING_UNREADABLE =
  "Can't read the ceiling file, so agents are capped at sonnet. Pick again to fix it.";
export const MAIN_RECOMMENDED = "opus";
export const MAIN_REASON =
  "Applies to every new Claude session, not this one. Opus recommended for main: it only delegates and reports, and judges well without Fable's cost.";

/** One plain line per Claude Code model alias (packages/modelchoice MODEL_ALIASES). */
export const MODEL_MEANINGS: Readonly<Record<string, string>> = {
  default: "Claude Code's own pick for your account",
  best: "the most capable model your account has",
  fable: "the strongest model",
  opus: "for hard and long tasks",
  sonnet: "fast and good at most work",
  haiku: "the fastest and cheapest",
  "opus[1m]": "Opus with a 1 million token context",
  "sonnet[1m]": "Sonnet with a 1 million token context",
  opusplan: "Opus while planning, Sonnet for the work",
};

/** `name` is main's model in words, or null while unknown. */
export function mainNowWords(hasMain: boolean, name: string | null): string {
  if (!hasMain) return "Now: no Claude session.";
  if (name === null) return "Now: model unknown.";
  return `Now: ${name}. To switch it now, use its model button on Home.`;
}

/** One picker option: null is Claude's "use my user settings". */
export function optionLabel(value: string | null): string {
  return value ?? "use my user settings";
}

/** The placeholder shown while the current value isn't one of the options. */
export function offListLabel(value: string | null): string {
  if (value === null) return optionLabel(null);
  return value === UNRECOGNISED ? "something unrecognised" : `other: ${value}`;
}
