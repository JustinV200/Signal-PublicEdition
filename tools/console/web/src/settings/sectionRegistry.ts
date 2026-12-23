// The Settings page's section registry (ds1 5): finds every
// `sections/<id>/section.tsx` by glob and puts them in page order, so adding a section
// never edits the page. Each module exports its `order` and a default component.
import type { ComponentType } from "react";

/** What a `sections/<id>/section.tsx` module exports. */
export interface SettingsSectionModule {
  order: number;
  default: ComponentType;
}

/** One found section. */
export interface SettingsSection {
  id: string;
  order: number;
  Component: ComponentType;
}

// `./sections/tools/section.tsx` -> `tools`.
const SECTION_PATH = /^\.\/sections\/([^/]+)\/section\.tsx$/;

/**
 * The sections in page order: by `order`, ties by id. A module without a finite number
 * `order` or a function default is skipped with console.error naming its path (one bad
 * section must not blank the page).
 *
 * @param modules path -> module, as import.meta.glob returns them.
 */
export function orderSections(modules: Readonly<Record<string, unknown>>): SettingsSection[] {
  const found: SettingsSection[] = [];
  for (const [path, module] of Object.entries(modules)) {
    const id = SECTION_PATH.exec(path)?.[1];
    if (!id) continue;
    const { order, default: Component } = module as Partial<SettingsSectionModule>;
    if (typeof order !== "number" || !Number.isFinite(order) || typeof Component !== "function") {
      console.error(`Settings section ${path} needs a numeric order and a default component`);
      continue;
    }
    found.push({ id, order, Component });
  }
  return found.sort((a, b) => a.order - b.order || a.id.localeCompare(b.id));
}

// Eager: the sections are small and the page shows them all at once.
const MODULES = import.meta.glob<SettingsSectionModule>("./sections/*/section.tsx", {
  eager: true,
});

/** The sections the glob finds, ordered. */
export const SETTINGS_SECTIONS: readonly SettingsSection[] = orderSections(MODULES);
