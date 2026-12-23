// The shapes of a page's settings layout (ToolPage.settingsLayout): which sections its side
// form has, which rows sit in each, and the controls a row uses in place of its type's
// default. The frame reads these; a page only builds them.
import type { ComponentType } from "react";
import type { SelectOption } from "../../../../ui";

/** A labelled slider over [min, max]; `format` words a value (`30 min`), the field shows it. */
export interface SliderSpec {
  kind: "slider";
  min: number;
  max: number;
  step: number;
  format: (value: number) => string;
}

/** A fixed-choice select (the ui Select): a saved value off the list stays shown and selected. */
export interface SelectSpec {
  kind: "select";
  options: readonly SelectOption[];
}

export type FieldControl = SliderSpec | SelectSpec;

/** One setting in a section; `control` unset = by its type, as in a plain form. */
export interface LayoutField {
  id: string;
  control?: FieldControl;
  /** Hidden behind the section's `Show N more`. */
  isMore?: boolean;
}

export interface SettingsSection {
  /** Stable, used for element ids: `camera`. */
  id: string;
  /** The h3: `Camera and fit`. */
  title: string;
  /** One quiet line under the title. */
  line?: string;
  fields: readonly LayoutField[];
  /** A page block after the shown fields (the calibration steps, a link). */
  Extra?: ComponentType;
}

/** A page's grouping of its settings. */
export interface SettingsLayout {
  /** The line under the Settings head. */
  intro: string;
  sections: readonly SettingsSection[];
}
