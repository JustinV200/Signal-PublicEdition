// The pure rules behind the shared Select: which options it shows (a saved value the list
// lacks stays in it), how they group, how a typeahead filters them, and how the arrow
// keys move. No React here, so each rule is tested on its own.
export interface SelectOption {
  value: string;
  label: string;
  /** Options with the same group sit under one heading; none sits above the headings. */
  group?: string;
}

export interface OptionGroup {
  /** "" for the options with no group. */
  group: string;
  options: SelectOption[];
}

/** More options than this get the typeahead. */
export const TYPEAHEAD_MIN_OPTIONS = 11;

/** The label of the "" option when nothing says otherwise. */
const NOT_SET_LABEL = "not set";

/**
 * `options`, with the current value first when the list lacks it: `<value> (<missingWords>)`,
 * or `emptyLabel` for "". Never drops or reorders the given options.
 */
export function withCurrent(
  options: readonly SelectOption[],
  value: string,
  missingWords: string,
  emptyLabel?: string,
): SelectOption[] {
  if (options.some((option) => option.value === value)) return [...options];
  const label = value === "" ? (emptyLabel ?? NOT_SET_LABEL) : `${value} (${missingWords})`;
  return [{ value, label }, ...options];
}

/** Options in groups, in the order each group first appears; the ungrouped come first. */
export function groupOptions(options: readonly SelectOption[]): OptionGroup[] {
  const groups = new Map<string, SelectOption[]>([["", []]]);
  for (const option of options) {
    const key = option.group ?? "";
    groups.set(key, [...(groups.get(key) ?? []), option]);
  }
  return [...groups]
    .filter(([, members]) => members.length > 0)
    .map(([group, members]) => ({ group, options: members }));
}

/** The options whose label or value holds `query` (case-insensitive, trimmed); all for "". */
export function matchOptions(options: readonly SelectOption[], query: string): SelectOption[] {
  const needle = query.trim().toLowerCase();
  if (needle === "") return [...options];
  return options.filter(
    (option) =>
      option.label.toLowerCase().includes(needle) || option.value.toLowerCase().includes(needle),
  );
}

/** The active row after an arrow key: it wraps at both ends; -1 (none) steps onto an end. */
export function moveActive(active: number, step: 1 | -1, count: number): number {
  if (count === 0) return -1;
  if (active < 0) return step === 1 ? 0 : count - 1;
  return (active + step + count) % count;
}
