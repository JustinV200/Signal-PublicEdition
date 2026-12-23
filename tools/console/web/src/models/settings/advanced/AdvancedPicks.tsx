// Settings > Models, "Advanced", closed at first with a summary of what's set inside: the
// usage cap, a model per role, and the local building trial.
import { useId } from "react";
import { ROLES } from "../../../api";
import type { Catalog, ModelSettings, Role } from "../../../api";
import { Select } from "../../../ui";
import { Line } from "../Line";
import { nameOf } from "../modelNames";
import styles from "../settings.module.css";
import type { SaveChoice } from "../useChoices";
import { useSave } from "../useSave";
import { AblitGroup } from "./AblitGroup";
import { LocalTrial } from "./LocalTrial";
import { advancedSummary, LET_IT_DECIDE, roleOptions, skipWords } from "./roleWords";
import { UsageCap } from "./UsageCap";

const ROLE_NAMES: Record<Role, [string, string?]> = {
  orchestration: ["Orchestration", "main and big jobs"],
  planning: ["Planning"],
  building: ["Building"],
  reviewing: ["Reviewing"],
  design: ["Design"],
};

interface AdvancedPicksProps {
  settings: ModelSettings;
  catalog: Catalog | null;
  ceiling: string | null;
  save: SaveChoice;
}

export function AdvancedPicks({ settings, catalog, ceiling, save }: AdvancedPicksProps) {
  const id = useId();
  const { run, problem, isSaving } = useSave();
  const choose = (role: Role, value: string) => {
    const before = settings.roles[role];
    if (isSaving) return;
    const stillOn = before ? nameOf(before, catalog) : LET_IT_DECIDE;
    void run(() => save(`role.${role}`, value || null), stillOn);
  };
  return (
    <details className={`${styles.fold} ${styles.advanced}`}>
      <summary>
        <b>Advanced</b> · {advancedSummary(settings)}
      </summary>
      <UsageCap cap={settings.usageCap} save={save} />
      <section className={styles.group} aria-labelledby={`${id}-roles`}>
        <h3 id={`${id}-roles`}>Models by role</h3>
        <p className={styles.hint}>
          A pick here wins over Signal's choice, but not over the highest model, the sources that
          are off, or the review rule.
        </p>
        <div className={styles.roles}>
          {ROLES.map((role) => {
            const [name, says] = ROLE_NAMES[role];
            const skipped = skipWords(role, settings, catalog);
            return (
              <div key={role} className={styles.role}>
                <label htmlFor={`${id}-${role}`}>
                  {name}
                  {says && <span className={styles.says}> {says}</span>}
                </label>
                <div>
                  <Select
                    id={`${id}-${role}`}
                    options={roleOptions(settings.roles[role], catalog, ceiling)}
                    value={settings.roles[role] ?? ""}
                    onChange={(value) => choose(role, value)}
                  />
                  {skipped && <Line shape="diamond">{skipped}</Line>}
                </div>
              </div>
            );
          })}
        </div>
        {problem && (
          <Line shape="cross" role="alert">
            {problem}
          </Line>
        )}
      </section>
      <LocalTrial trial={settings.trial} catalog={catalog} save={save} />
      <AblitGroup allowed={settings.abliterated} save={save} />
    </details>
  );
}
