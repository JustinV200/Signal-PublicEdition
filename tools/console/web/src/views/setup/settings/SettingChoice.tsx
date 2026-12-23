// The control for a setting that comes from a list: a Select of the schema's fixed `choices`
// (a model setting gets ModelChoice: the recommended pick, the ceiling)
// (a checkbox group for a list setting),
// or of a live list the tool's page reads (`choicesFrom`). While the live list is being read
// the saved value shows as `<value> (reading the list…)`; when it can't be read the plain
// text box comes back, with the reason in words, so the value can still be typed and saved.
import type { SettingRow } from "../../../api";
import { ModelChoice } from "../../../models";
import { Mark, Select } from "../../../ui";
import type { SelectOption } from "../../../ui";
import { ChoiceChecks } from "./ChoiceChecks";
import { useSettingChoices } from "./useSettingChoices";

interface SettingChoiceProps {
  row: SettingRow;
  inputId: string;
  draft: string;
  onChange: (text: string) => void;
  /** The class the plain text box uses in this form (for the failed-list fallback). */
  textClassName: string;
}

/** The list with a first "" option when the setting names one, so a chosen value can be undone. */
function withEmpty(options: readonly SelectOption[], emptyLabel: string): SelectOption[] {
  return emptyLabel && !options.some((option) => option.value === "")
    ? [{ value: "", label: emptyLabel }, ...options]
    : [...options];
}

/** The Select (or the text box, when a live list can't be read) for one setting. */
export function SettingChoice({
  row,
  inputId,
  draft,
  onChange,
  textClassName,
}: SettingChoiceProps) {
  const choices = useSettingChoices(row.choicesFrom);
  // A per-tool model setting: model words, the recommended pick and the ceiling (models/).
  if (row.isModel && row.choices && row.type !== "list") {
    return (
      <ModelChoice
        inputId={inputId}
        choices={row.choices}
        recommended={row.recommended}
        draft={draft}
        onChange={onChange}
      />
    );
  }
  if (row.choices && row.type === "list") {
    return (
      <ChoiceChecks
        legend={row.description || row.id}
        choices={row.choices}
        draft={draft}
        onChange={onChange}
      />
    );
  }
  if (row.choices) {
    const options = row.choices.map((value) => ({ value, label: value }));
    return <Select id={inputId} options={options} value={draft} onChange={onChange} />;
  }
  if (choices.kind === "failed") {
    return (
      <>
        <input
          id={inputId}
          className={textClassName}
          type="text"
          value={draft}
          onChange={(event) => onChange(event.target.value)}
        />
        <span role="status">
          <Mark shape="cross" /> Couldn&apos;t read the list: {choices.words}. You can still type a
          value.
        </span>
      </>
    );
  }
  if (choices.kind === "reading") {
    return (
      <Select
        id={inputId}
        options={withEmpty([], row.emptyLabel)}
        value={draft}
        onChange={onChange}
        missingWords="reading the list…"
        emptyLabel={row.emptyLabel || undefined}
      />
    );
  }
  const { list } = choices;
  return (
    <>
      <Select
        id={inputId}
        options={withEmpty(list.options, row.emptyLabel)}
        value={draft}
        onChange={onChange}
        missingWords={list.missing}
        emptyLabel={row.emptyLabel || undefined}
      />
      {list.options.length === 0 && list.empty && <span role="status">{list.empty}</span>}
    </>
  );
}
