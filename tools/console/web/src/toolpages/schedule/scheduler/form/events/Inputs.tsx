// The two controls every event field is made of: a text (or number) box and a select, each in a
// `Field` with its hint and error, wired to one draft box by name. Used by `OutsideFields` and
// `SignalFields`.
import type { ReactNode } from "react";
import { Select } from "../../../../../ui";
import type { SelectOption } from "../../../../../ui";
import { Field, fieldAria } from "../Field";
import type { SectionProps } from "../Field";
import type { FormDraft } from "../model/draft";
import styles from "../form.module.css";

/** The draft boxes that hold text. */
type TextBox = { [K in keyof FormDraft]: FormDraft[K] extends string ? K : never }[keyof FormDraft];

interface FieldBase extends SectionProps {
  id: string;
  label: string;
  field: TextBox;
  hint?: ReactNode;
}

const patchOf = (field: TextBox, value: string) => ({ [field]: value }) as Partial<FormDraft>;

/** A text box (or a number box with `isNumber`). */
export function TextField({
  id,
  label,
  field,
  hint,
  isNumber = false,
  min,
  max,
  suffix,
  step,
  draft,
  set,
  errors,
}: FieldBase & {
  isNumber?: boolean;
  min?: number;
  max?: number;
  suffix?: string;
  step?: number | "any";
}) {
  return (
    <Field id={id} label={label} hint={hint} error={errors[field]}>
      <input
        id={id}
        type={isNumber ? "number" : "text"}
        min={min}
        max={max}
        step={step}
        className={isNumber ? styles.number : `${styles.input} ${styles.wide}`}
        value={draft[field]}
        onChange={(event) => set(patchOf(field, event.target.value))}
        {...fieldAria(id, errors[field], hint !== undefined)}
      />
      {suffix && <span className={styles.quiet}>{suffix}</span>}
    </Field>
  );
}

/** A Select over `options`; `empty` adds a first `value=""` choice, and a saved value the list lacks is kept. */
export function ChoiceField({
  id,
  label,
  field,
  hint,
  options,
  empty,
  disabledReason,
  missingWords,
  draft,
  set,
  errors,
}: FieldBase & {
  options: readonly SelectOption[];
  empty?: string;
  /** Off, with this reason as its tooltip (while the options are still being read). */
  disabledReason?: string;
  /** After a saved value the list lacks; Select's default is "not available". */
  missingWords?: string;
}) {
  return (
    <Field id={id} label={label} hint={hint} error={errors[field]}>
      <Select
        id={id}
        options={empty === undefined ? options : [{ value: "", label: empty }, ...options]}
        value={draft[field]}
        onChange={(value) => set(patchOf(field, value))}
        disabledReason={disabledReason}
        missingWords={missingWords}
        {...fieldAria(id, errors[field], hint !== undefined)}
      />
    </Field>
  );
}
