// One model, effort or ceiling picker: the shared Select over the server's fixed list.
// Choosing an option sends its index, never its text; a hidden option (above the ceiling) is
// left out but every shown one keeps its original index. While the current
// value isn't in the list (a hand-edited settings value),
// or can't be known (an unreadable settings file), the Select shows a
// placeholder that names it. A pick sends focus back to the composer.
import { focusInput } from "../input";
import { Select } from "../ui";
import { offListLabel, optionLabel } from "./modelWords";

interface PickSelectProps {
  /** For the visible `<label htmlFor>` beside it. */
  id: string;
  /** Accessible name, e.g. "Claude effort" (it contains the visible label's word). */
  label: string;
  options: (string | null)[];
  current: string | null;
  onPick: (index: number) => void;
  /** Set, it disables the picker and becomes its tooltip. */
  disabledReason?: string;
  /** Set when the current value can't be known: shown as the placeholder whatever `current` is. */
  unknownLabel?: string;
  /** How an option reads; default `optionLabel` (null: "use my user settings"). */
  labelOf?: (value: string | null) => string;
  /** Options this returns true for are left out. */
  isHidden?: (value: string | null) => boolean;
  /** After a current value that `isHidden` hides, e.g. `above the ceiling: runs use sonnet`. */
  hiddenWords?: string;
}

/** A labelled select; the parent decides what a pick does. */
export function PickSelect({
  id,
  label,
  options,
  current,
  onPick,
  disabledReason,
  unknownLabel,
  labelOf = optionLabel,
  isHidden,
  hiddenWords,
}: PickSelectProps) {
  const index = unknownLabel ? -1 : options.indexOf(current);
  const isCurrentHidden = index >= 0 && Boolean(isHidden?.(current));
  const placeholder = isCurrentHidden
    ? `${current} (${hiddenWords ?? "above the ceiling"})`
    : (unknownLabel ?? offListLabel(current));
  return (
    <Select
      id={id}
      aria-label={label}
      disabledReason={disabledReason}
      options={options.flatMap((value, position) =>
        isHidden?.(value) ? [] : [{ value: String(position), label: labelOf(value) }],
      )}
      value={index < 0 || isCurrentHidden ? "" : String(index)}
      emptyLabel={placeholder}
      onChange={(value) => {
        onPick(Number(value));
        // Off the picker, so a letter typed next goes to the input, not the select's type-ahead.
        focusInput();
      }}
    />
  );
}
