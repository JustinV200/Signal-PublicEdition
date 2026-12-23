// Settings > Appearance (ds1 5.3): the look package's switcher, every theme the theme glob
// finds plus High contrast, shown at once and saved.
import { LookSwitcher } from "../../../look";
import { Section } from "../../../settingskit";

/** Where the section sits on the page (the numbers are in settings/README.md). */
export const order = 30;

/** The appearance section. */
export default function AppearanceSettings() {
  return (
    <Section title="Appearance">
      <LookSwitcher />
    </Section>
  );
}
