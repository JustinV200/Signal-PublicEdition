// One labelled field of the form (ds7 3, the frame's settings-form look): the 600 label above,
// the hint under it in --fg-2, then, under the control, the scheduler's words for a wrong value
// with the cross mark (never colour alone). The control gets `aria-describedby` and
// `aria-invalid` from `fieldAria`, so a screen reader hears the same words.
import type { ReactNode } from "react";
import { Mark } from "../../../../ui";
import type { FieldName } from "./model/errorFields";
import type { FormDraft } from "./model/draft";
import styles from "./form.module.css";

/** The words under each field that has a wrong value (live preview or a refused save). */
export type FieldErrors = Partial<Record<FieldName, string>>;

/** What every section gets: the draft, how to change it, and the errors to show. */
export interface SectionProps {
  draft: FormDraft;
  set: (patch: Partial<FormDraft>) => void;
  errors: FieldErrors;
}

/** The ARIA a control needs to point at its hint and error (`<id>-hint`, `<id>-error`). */
export function fieldAria(
  id: string,
  error: string | undefined,
  hasHint: boolean,
): { "aria-describedby"?: string; "aria-invalid"?: true } {
  const ids = [hasHint && `${id}-hint`, error && `${id}-error`].filter(Boolean);
  return {
    ...(ids.length ? { "aria-describedby": ids.join(" ") } : {}),
    ...(error ? { "aria-invalid": true as const } : {}),
  };
}

interface FieldProps {
  /** The control's id (or, for a group, the group's name: its error and hint ids derive from it; the inputs carry the aria). */
  id: string;
  label?: ReactNode;
  hint?: ReactNode;
  error?: string;
  /** The label names a group of controls (days, Stop, a switch), not one input. */
  isGroup?: boolean;
  children: ReactNode;
}

/** A label, the control, its hint and its error. */
export function Field({ id, label, hint, error, isGroup = false, children }: FieldProps) {
  return (
    <div
      className={styles.field}
      role={isGroup ? "group" : undefined}
      aria-labelledby={isGroup && label ? `${id}-label` : undefined}
    >
      {label &&
        (isGroup ? (
          <span id={`${id}-label`} className={styles.label}>
            {label}
          </span>
        ) : (
          <label htmlFor={id} className={styles.label}>
            {label}
          </label>
        ))}
      <div className={styles.control}>{children}</div>
      {hint && (
        <span id={`${id}-hint`} className={styles.hint}>
          {hint}
        </span>
      )}
      {error && (
        <span id={`${id}-error`} className={styles.error}>
          <Mark shape="cross" />
          {error}
        </span>
      )}
    </div>
  );
}
