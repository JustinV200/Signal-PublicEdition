// Public entry point of the new shell's Settings page (plan Overlap rules: the shell
// imports Settings only through here). The page is its sections, found by glob under
// `sections/` and shown in their `order` (ds1 5); there is no header of its own, since
// the tab names the page.
import { SETTINGS_SECTIONS } from "./sectionRegistry";

export type { SettingsSectionModule } from "./sectionRegistry";

/** The Settings page the new shell mounts for the `system` and `setup` views. */
export function SettingsPage() {
  return (
    <div className="frame view">
      {SETTINGS_SECTIONS.map(({ id, Component }) => (
        <Component key={id} />
      ))}
    </div>
  );
}
