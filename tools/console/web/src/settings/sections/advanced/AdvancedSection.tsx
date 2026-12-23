// Settings' ADVANCED section (plan D15; ds1 5.6, "things you rarely need"): the old System
// page's groups that fit nowhere else, in ds1's order. UPDATES (the public edition
// only), YOU (the Away/Here switch), CONSOLE HEALTH (the console's own health
// checks), DEVICES (the device rows and the camera) and HEADER USAGE (the
// header's usage windows). It holds the one devices poll (YOU
// and DEVICES share its answer), so the poll runs only while Settings is open
// and the page is visible.
import { HeaderUsageChoice } from "../../../uiprefs";
import { AwayControl, DeviceList, DevicesMeta, useDevices } from "../../../views/devices";
import { ConsoleSection } from "./ConsoleSection";
import { Section, sectionStyles } from "../../../settingskit";
import styles from "./advanced.module.css";
import { UpdatesSection } from "./updates";

/** The advanced section and its groups. */
export function AdvancedSection() {
  const { payload, error, readAt, setAway } = useDevices();
  return (
    <Section
      title="Advanced"
      meta={<span className={sectionStyles.meta}>things you rarely need</span>}
    >
      <div className={styles.groups}>
        <UpdatesSection />
        {payload && <AwayControl away={payload.away} onChange={setAway} />}
        <ConsoleSection />
        <Section title="Devices" meta={<DevicesMeta error={error} readAt={readAt} />}>
          <DeviceList devices={payload?.devices ?? []} />
        </Section>
        <Section title="Header usage">
          <HeaderUsageChoice />
        </Section>
      </div>
    </Section>
  );
}
