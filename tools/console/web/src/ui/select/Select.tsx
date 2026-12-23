// The console's one picker for a value from a list: a native <select> (with <optgroup>s)
// for 10 options or fewer, and a typeahead combobox from 11. A value the list lacks stays
// selected, shown as `<value> (<missing words>)`; the control never changes the value by
// itself, only when the owner picks.
import { Combobox } from "./Combobox";
import { groupOptions, TYPEAHEAD_MIN_OPTIONS, withCurrent } from "./options";
import type { SelectOption } from "./options";
import styles from "./select.module.css";

export interface SelectProps {
  /** The control's id, for <label htmlFor>. */
  id: string;
  options: readonly SelectOption[];
  value: string;
  onChange: (value: string) => void;
  /** After a value the list lacks; default "not available". */
  missingWords?: string;
  /** The label of the "" option (e.g. "none (signup tool off)"). */
  emptyLabel?: string;
  /** Off, with this reason as its title (as Button's disabledReason). */
  disabledReason?: string;
  className?: string;
  /** An accessible name when there is no <label htmlFor>; it is also the tooltip. */
  "aria-label"?: string;
  "aria-describedby"?: string;
  /** A wrong value: the field shows its error words and the control says so to a screen reader. */
  "aria-invalid"?: boolean;
}

/** A native select up to 10 options, a typeahead combobox past that. */
export function Select({
  id,
  options,
  value,
  onChange,
  missingWords = "not available",
  emptyLabel,
  disabledReason,
  className,
  "aria-label": ariaLabel,
  "aria-describedby": describedBy,
  "aria-invalid": invalid,
}: SelectProps) {
  const all = withCurrent(options, value, missingWords, emptyLabel);
  const joined = className ? `${styles.select} ${className}` : styles.select;
  if (all.length >= TYPEAHEAD_MIN_OPTIONS) {
    return (
      <Combobox
        id={id}
        options={all}
        value={value}
        onChange={onChange}
        disabledReason={disabledReason}
        className={joined}
        aria-label={ariaLabel}
        aria-describedby={describedBy}
        aria-invalid={invalid}
      />
    );
  }
  return (
    <select
      id={id}
      className={joined}
      value={value}
      disabled={Boolean(disabledReason)}
      title={disabledReason ?? ariaLabel}
      aria-label={ariaLabel}
      aria-describedby={describedBy}
      aria-invalid={invalid}
      onChange={(event) => onChange(event.target.value)}
    >
      {groupOptions(all).map(({ group, options: members }) =>
        group === "" ? (
          members.map((option) => <OptionRow key={option.value} option={option} />)
        ) : (
          <optgroup key={group} label={group}>
            {members.map((option) => (
              <OptionRow key={option.value} option={option} />
            ))}
          </optgroup>
        ),
      )}
    </select>
  );
}

function OptionRow({ option }: { option: SelectOption }) {
  return <option value={option.value}>{option.label}</option>;
}
