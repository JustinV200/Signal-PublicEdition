// One setting as a form field (ds3 frame spec 3.7), by type: text for str, list and
// times, a short number box with its unit and range for int and float, the ui Switch with
// On/Off words for bool, and a Select for a setting with `choices` or a live list. A page's
// extra for the field (the Audio hub's voice Preview) shows under the control. A page's
// settings layout may give a field a slider or a labelled select in place of its type's
// control (a slider whose saved text isn't a number falls back to the number box). The
// description is the label above the control, the hint
// sits under it; flags after the control say `! placeholder: replace it`,
// `default` or `edited` in words, so none rests on colour or shade alone. A
// refused value's words show under the field.
// TODO: a setting a future schema marks secret should show `set · change it in a
// terminal` and no value (ds3 frame spec 3.7); no schema has one yet.
import { useContext } from "react";
import type { PageSettingRow } from "../../../api";
import { Mark, Select, Switch } from "../../../ui";
import { fieldHint, fieldKind, rangeWords, SettingChoice, valueText } from "../../../views/setup";
import type { FieldControl } from "./layout/types";
import { SliderControl, sliderPosition } from "./layout/SliderControl";
import { SettingExtrasContext } from "./settingExtras";
import styles from "./side.module.css";

interface SettingFieldProps {
  row: PageSettingRow;
  /** What the control shows now (the saved text until the owner edits it). */
  draft: string;
  /** Why the last save refused this value; "" when it didn't. */
  refusal: string;
  /** The page layout's control for this field, in place of the one its type gets. */
  control?: FieldControl;
  onChange: (text: string) => void;
}

/** The flag after the control: edited, default, or none. */
function flagFor(row: PageSettingRow, draft: string): "edited" | "default" | null {
  if (draft !== valueText(row.value, row.type)) return "edited";
  return valueText(row.default, row.type) === draft ? "default" : null;
}

interface InnerProps {
  row: PageSettingRow;
  draft: string;
  inputId: string;
  describedBy?: string;
  onChange: (text: string) => void;
}

/** The control a type gets with no layout control: a Switch, a choice list, or its input. */
function PlainControl({ row, draft, inputId, describedBy, onChange }: InnerProps) {
  const kind = fieldKind(row.type);
  if (kind === "checkbox") {
    return (
      <Switch
        label={row.description || row.id}
        isOn={draft === "yes"}
        aria-describedby={describedBy}
        onChange={(on) => onChange(on ? "yes" : "no")}
      />
    );
  }
  if (row.choices || row.choicesFrom) {
    return (
      <SettingChoice
        row={row}
        inputId={inputId}
        draft={draft}
        onChange={onChange}
        textClassName={styles.textInput}
      />
    );
  }
  return (
    <input
      id={inputId}
      className={kind === "number" ? styles.numberInput : styles.textInput}
      type={kind}
      step={row.type === "float" ? "any" : undefined}
      min={row.min ?? undefined}
      max={row.max ?? undefined}
      value={draft}
      aria-describedby={describedBy}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

/** The layout's slider or select for a field; null when it has none (or a slider can't place the draft). */
function layoutControl(
  control: FieldControl | undefined,
  { draft, inputId, describedBy, onChange }: InnerProps,
) {
  if (control?.kind === "slider" && sliderPosition(draft, control)) {
    return (
      <SliderControl
        id={inputId}
        draft={draft}
        spec={control}
        describedBy={describedBy}
        onChange={onChange}
      />
    );
  }
  if (control?.kind !== "select") return null;
  return (
    <Select
      id={inputId}
      options={control.options}
      value={draft}
      onChange={onChange}
      missingWords="saved, not in this list"
      aria-describedby={describedBy}
    />
  );
}

/** The control itself: the layout's, or the one the setting's type gets. */
function ControlView({ control, ...inner }: InnerProps & { control?: FieldControl }) {
  return layoutControl(control, inner) ?? <PlainControl {...inner} />;
}

/** Whether the field shows a number box (it then shows its unit and range; a slider has its own words). */
function isNumberBox(row: PageSettingRow, draft: string, control?: FieldControl): boolean {
  if (fieldKind(row.type) !== "number") return false;
  return !control || (control.kind === "slider" && !sliderPosition(draft, control));
}

/** What follows a control: unit and range (a number box), then placeholder, default, edited. */
function FieldFlags({
  row,
  flag,
  isNumberBox,
}: {
  row: PageSettingRow;
  flag: "edited" | "default" | null;
  isNumberBox: boolean;
}) {
  return (
    <>
      {isNumberBox && row.unit && <span className={styles.quiet}>{row.unit}</span>}
      {isNumberBox && rangeWords(row) && <span className={styles.quiet}>{rangeWords(row)}</span>}
      {row.isPlaceholder && (
        <span className={styles.placeholderFlag}>! placeholder: replace it</span>
      )}
      {flag === "default" && <span className={styles.defaultFlag}>default</span>}
      {flag === "edited" && <span className={styles.editedFlag}>edited</span>}
    </>
  );
}

/** A labelled control for one setting. */
export function SettingField({ row, draft, refusal, control, onChange }: SettingFieldProps) {
  const kind = fieldKind(row.type);
  const inputId = `frame-setting-${row.id}`;
  const hint = fieldHint(row);
  const flag = flagFor(row, draft);
  const label = row.description || row.id;
  const Extra = useContext(SettingExtrasContext)[row.id];
  return (
    <div className={styles.field}>
      {kind === "checkbox" ? (
        <span className={styles.fieldLabel}>{label}</span>
      ) : (
        <label htmlFor={inputId} className={styles.fieldLabel}>
          {label}
        </label>
      )}
      <div className={styles.control}>
        <ControlView
          row={row}
          draft={draft}
          control={control}
          inputId={inputId}
          describedBy={hint ? `${inputId}-hint` : undefined}
          onChange={onChange}
        />
        <FieldFlags row={row} flag={flag} isNumberBox={isNumberBox(row, draft, control)} />
      </div>
      {Extra && <Extra draft={draft} />}
      {hint && (
        <span id={`${inputId}-hint`} className={styles.hint}>
          {hint}
        </span>
      )}
      {refusal && (
        <span className={styles.refused}>
          <Mark shape="cross" /> {refusal}
        </span>
      )}
    </div>
  );
}
