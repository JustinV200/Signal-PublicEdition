// A form section (the fieldset with its legend) that a source may lock. Locked, it is a
// `<fieldset disabled>` with its words under the legend. Its fields are drawn (disabled) only
// when `keepFields` says they show something real, like an event wait's trigger; otherwise the
// words stand alone, so a tool's Action never shows an empty prompt that isn't its own.
import type { ReactNode } from "react";
import { LockedNote } from "./LockedNote";
import styles from "../form.module.css";

interface LockedSectionProps {
  legend: string;
  /** Used for the note's id; no spaces. */
  id: string;
  /** Why it is locked; undefined: an ordinary section. */
  lockedReason?: string;
  /** Draw the fields (disabled) under the words when locked. */
  keepFields?: boolean;
  children: ReactNode;
}

/** The section: ordinary, or locked with its words. */
export function LockedSection({
  legend,
  id,
  lockedReason,
  keepFields,
  children,
}: LockedSectionProps) {
  return (
    <fieldset className={styles.section} disabled={lockedReason !== undefined}>
      <legend className={styles.legend}>{legend}</legend>
      {lockedReason !== undefined && <LockedNote id={`${id}-locked`} words={lockedReason} />}
      {(lockedReason === undefined || keepFields) && children}
    </fieldset>
  );
}
