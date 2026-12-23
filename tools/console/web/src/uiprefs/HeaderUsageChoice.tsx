// Settings > Advanced's Header usage: a checkbox per usage window (5-hour,
// weekly) for the new shell's header, and a line saying what shows. A tick is
// saved to .state/ui.json at once and the header follows; a failed save says
// why and the boxes keep the saved choice.
import { USAGE_WINDOW_NAMES } from "../api";
import type { UsageWindowName } from "../api";
import { Mark } from "../ui";
import styles from "./uiprefs.module.css";
import { useSaveUiPrefs } from "./useUiPrefs";

const WINDOW_LABELS: Readonly<Record<UsageWindowName, string>> = {
  fiveHour: "5-hour window",
  sevenDay: "Weekly window",
};

/** What the header shows, in words, for `count` ticked windows. */
function headerUsageLine(count: number): string {
  if (count >= USAGE_WINDOW_NAMES.length) return "Both show in the header.";
  return count === 1
    ? "One window shows in the header."
    : "Nothing about usage shows in the header.";
}

/** The window checkboxes and their status line. */
export function HeaderUsageChoice() {
  const { prefs, isSaving, problem, save } = useSaveUiPrefs();
  const shown = prefs.usageWindows;

  const toggle = (name: UsageWindowName, isOn: boolean) => {
    const next = USAGE_WINDOW_NAMES.filter((window) =>
      window === name ? isOn : shown.includes(window),
    );
    void save({ usageWindows: next });
  };

  return (
    <div className={styles.body}>
      {/* Named, not titled: the section around it shows the title. */}
      <fieldset className={styles.checks} disabled={isSaving} aria-label="Header usage">
        {USAGE_WINDOW_NAMES.map((name) => (
          <label key={name} className={styles.check}>
            <input
              type="checkbox"
              checked={shown.includes(name)}
              onChange={(event) => toggle(name, event.target.checked)}
            />
            {WINDOW_LABELS[name]}
          </label>
        ))}
      </fieldset>
      <p className={styles.quiet} role="status">
        {isSaving ? "Saving…" : headerUsageLine(shown.length)}
      </p>
      {problem && (
        <p role="alert" className={styles.problem}>
          <Mark shape="cross" /> Not saved: {problem}
        </p>
      )}
    </div>
  );
}
