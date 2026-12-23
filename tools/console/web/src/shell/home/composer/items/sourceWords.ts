// The line that says which of two same-named skills a pick will run.
import { sourceLook } from "../../../../skills";
import type { Binding } from "../send/slashDraft";

/** "Runs Yours: ponytail (<path>), not the Signal one." With no other skill of the name, the clash is a command. */
export function bindingWords(binding: Binding): string {
  const others = binding.otherSources.map((source) => `the ${sourceLook(source).word} one`);
  const not = others.length ? others.join(" or ") : `the /${binding.name} command`;
  return `Runs ${sourceLook(binding.source).word}: ${binding.name} (${binding.path}), not ${not}.`;
}
