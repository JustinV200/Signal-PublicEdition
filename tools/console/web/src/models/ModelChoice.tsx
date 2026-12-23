// The dropdown for a per-tool model setting (a setup row with `is_model`): the shared Select
// over the row's model aliases, with `Use the default` for `default`, `(recommended)` after the
// row's recommended pick, and the options above the ceiling left out (named in a line under
// it). A saved value the ceiling hides stays selected as `<value> (above the ceiling: runs use
// X)`; any other value the list lacks reads `<value> (saved, not in this list)`.
import { useStore } from "../state";
import { Select } from "../ui";
import { isAboveCeiling } from "./modelTier";
import { aboveCeilingWords, ceilingHiddenWords, modelSelectOptions } from "./modelOptions";

interface ModelChoiceProps {
  inputId: string;
  choices: readonly string[];
  recommended: string | null;
  draft: string;
  onChange: (value: string) => void;
  describedBy?: string;
}

/** A model Select that follows the ceiling. */
export function ModelChoice({
  inputId,
  choices,
  recommended,
  draft,
  onChange,
  describedBy,
}: ModelChoiceProps) {
  const ceiling = useStore().state.server?.models?.agents?.ceiling ?? null;
  const { options, hidden } = modelSelectOptions(choices, recommended, ceiling);
  const hiddenWords = ceilingHiddenWords(ceiling, hidden);
  return (
    <>
      <Select
        id={inputId}
        options={options}
        value={draft}
        onChange={onChange}
        missingWords={
          isAboveCeiling(draft, ceiling) ? aboveCeilingWords(ceiling) : "saved, not in this list"
        }
        aria-describedby={describedBy}
      />
      {hiddenWords && <span role="status">{hiddenWords}</span>}
    </>
  );
}
