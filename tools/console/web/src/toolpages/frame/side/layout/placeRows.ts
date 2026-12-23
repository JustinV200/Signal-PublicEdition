// Puts a page's settings rows into its layout's sections (pure). The side form calls it
// once per render; a row the layout doesn't name goes to `other`.
import type { PageSettingRow } from "../../../../api";
import type { FieldControl, SettingsLayout, SettingsSection } from "./types";

export interface PlacedSection {
  section: SettingsSection;
  shown: PageSettingRow[];
  more: PageSettingRow[];
}

export interface PlacedRows {
  sections: PlacedSection[];
  other: PageSettingRow[];
  controls: ReadonlyMap<string, FieldControl>;
}

/** Every id the layout names. */
export function layoutIds(layout: SettingsLayout): ReadonlySet<string> {
  return new Set(layout.sections.flatMap((section) => section.fields.map((field) => field.id)));
}

/** A row whose key is missing from its file (value null) shows its default: the tool runs with it. */
export function withSavedDefault(row: PageSettingRow): PageSettingRow {
  return row.value === null && row.default !== null ? { ...row, value: row.default } : row;
}

/**
 * Rows into the layout's sections, in layout order; the rest go to `other` in their order.
 * A layout id with no row is skipped (an older setup); a section with no rows is dropped
 * unless it has an `Extra`.
 */
export function placeRows(rows: readonly PageSettingRow[], layout: SettingsLayout): PlacedRows {
  const byId = new Map(rows.map((row) => [row.id, row]));
  const controls = new Map<string, FieldControl>();
  const sections: PlacedSection[] = [];
  for (const section of layout.sections) {
    const placed: PlacedSection = { section, shown: [], more: [] };
    for (const field of section.fields) {
      const row = byId.get(field.id);
      if (!row) continue;
      (field.isMore ? placed.more : placed.shown).push(row);
      if (field.control) controls.set(field.id, field.control);
    }
    if (placed.shown.length + placed.more.length > 0 || section.Extra) sections.push(placed);
  }
  const named = layoutIds(layout);
  return { sections, other: rows.filter((row) => !named.has(row.id)), controls };
}
