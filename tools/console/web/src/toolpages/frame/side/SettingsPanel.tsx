// The side column's SETTINGS section (ds3 frame spec 3.7): the tool's basic settings
// as a form, the count of placeholders still to replace, or `No settings` in words.
// Advanced-level settings live in the Advanced drawer, not here, unless the page's settings
// layout places them: then every row it names shows here in its sections.
import type { ReactNode } from "react";
import type { PageSettingRow } from "../../../api";
import type { PartState } from "../data/mergeRead";
import { Mark } from "../../../ui";
import { HealthFix } from "../../../views/setup";
import { fileGroups } from "./fileGroups";
import { layoutIds } from "./layout/placeRows";
import type { SettingsLayout } from "./layout/types";
import layoutStyles from "./layout/layout.module.css";
import { SettingsForm } from "./SettingsForm";
import styles from "./side.module.css";

interface SettingsPanelProps {
  tool: string;
  /** The tool's short name, for `<name> is set up and runs with its defaults`. */
  name: string;
  part: PartState<PageSettingRow[]>;
  /** False for a tool that isn't set up yet: its no-settings line says so. */
  isSetUp: boolean;
  /** The page's own grouping of its settings; unset, the plain basic-rows form. */
  layout?: SettingsLayout;
  onSaved: () => Promise<void>;
  /** The page's own settings, after the form; with them, no setup settings goes unsaid. */
  extra?: ReactNode;
}

/** `2 placeholders left`; "" for none. */
function placeholderWords(rows: readonly PageSettingRow[]): string {
  const count = rows.filter((row) => row.isPlaceholder).length;
  return count === 0 ? "" : `${count} ${count === 1 ? "placeholder" : "placeholders"} left`;
}

/** The SETTINGS section. */
export function SettingsPanel(props: SettingsPanelProps) {
  const { tool, name, part, isSetUp, layout, onSaved, extra } = props;
  const placed = layout ? layoutIds(layout) : null;
  const rows = (part.data ?? []).filter((row) => row.level === "basic" || placed?.has(row.id));
  let body;
  if (part.data === null) {
    body = part.error ? (
      <>
        <p className={styles.bad}>
          <Mark shape="cross" /> Couldn&apos;t read the settings: {part.error.error}
        </p>
        {(part.error.fix || part.error.command) && (
          <HealthFix fix={part.error.fix} command={part.error.command} />
        )}
      </>
    ) : (
      <p className={styles.quiet}>Reading settings…</p>
    );
  } else if (part.data.length === 0) {
    body = extra ? null : (
      <p className={styles.quiet}>
        {isSetUp
          ? `No settings. ${name} is set up and runs with its defaults.`
          : `No settings until ${name} is set up.`}
      </p>
    );
  } else if (rows.length === 0) {
    body = <p className={styles.quiet}>No everyday settings. The rest are under Advanced.</p>;
  } else {
    body = (
      <>
        {layout && <p className={layoutStyles.intro}>{layout.intro}</p>}
        <SettingsForm
          tool={tool}
          rows={rows}
          groupByFile={!layout && fileGroups(rows).length > 1}
          layout={layout}
          onSaved={onSaved}
        />
      </>
    );
  }
  return (
    <section className={styles.section} aria-labelledby="frame-settings-h">
      <div className={styles.sectionHead}>
        <h2 id="frame-settings-h" className="hud-label">
          Settings
        </h2>
        <span className={styles.headWords}>{placeholderWords(rows)}</span>
      </div>
      {body}
      {extra}
    </section>
  );
}
