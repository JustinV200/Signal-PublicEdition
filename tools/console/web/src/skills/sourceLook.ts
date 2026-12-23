// How a skill's source reads: the tag's word and shape. Shared by the composer's
// skills list and Settings > Skills so both say the same thing.
import type { MarkShape } from "../ui";

export interface SourceLook {
  shape: MarkShape;
  word: string;
}

const PLUGIN_PREFIX = "plugin ";
/** A plugin id is `<plugin>@<marketplace>`; only the plugin reads in words. */
const MARKETPLACE_SEPARATOR = "@";

/**
 * repo -> square "Signal"; user -> disc "Yours"; "plugin X@m" -> diamond "Plugin: X";
 * anything else -> diamond, the label itself.
 */
export function sourceLook(source: string): SourceLook {
  if (source === "repo") return { shape: "square", word: "Signal" };
  if (source === "user") return { shape: "disc", word: "Yours" };
  if (source.startsWith(PLUGIN_PREFIX)) {
    const id = source.slice(PLUGIN_PREFIX.length).split(MARKETPLACE_SEPARATOR)[0];
    return { shape: "diamond", word: `Plugin: ${id}` };
  }
  return { shape: "diamond", word: source };
}
