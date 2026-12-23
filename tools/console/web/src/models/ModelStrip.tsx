// Settings > Models, "Main": what main runs now and the next session's model and effort.
// Like the Away/Here toggle, a pick acts directly (POST /api/models) on the owner's click
// instead of asking Claude.
import { Fragment, useId } from "react";
import type { Catalog, ModelsState } from "../api";
import { useStore } from "../state";
import { aboveCeilingWords, modelOptionLabel } from "./modelOptions";
import { isAboveCeiling } from "./modelTier";
import {
  MAIN_RECOMMENDED,
  MAIN_REASON,
  mainNowWords,
  optionLabel,
  UNREADABLE_LABEL,
  UNREADABLE_REASON,
} from "./modelWords";
import { PickSelect } from "./PickSelect";
import { Line, settingsStyles as styles } from "./settings";
import { nameOf } from "./settings/modelNames";
import { usePick } from "./usePick";

const FIELDS = [
  ["model", "Next session's model"],
  ["effort", "Next session's effort"],
] as const;

/** Main's model options: the recommended one says so. */
const mainModelLabel = (value: string | null): string =>
  value === null ? optionLabel(null) : modelOptionLabel(value, MAIN_RECOMMENDED);

export function ModelStrip({ models, catalog }: { models: ModelsState; catalog: Catalog | null }) {
  const id = useId();
  const { pick, problem, savingReason } = usePick();
  const main = useStore().state.agents.tree?.main ?? null;
  const ceiling = models.agents?.ceiling ?? null;
  const { next } = models.orchestrator;
  const running = main?.model ? nameOf(main.model, catalog) : null;
  return (
    <section className={styles.group} aria-labelledby={`${id}-title`}>
      <h3 id={`${id}-title`}>Main</h3>
      <p className={styles.hint}>{mainNowWords(main !== null, running)}</p>
      <div className={`${styles.pick} ${styles.two}`}>
        {FIELDS.map(([field, label]) => (
          <Fragment key={field}>
            <label htmlFor={`${id}-${field}`}>{label}</label>
            <PickSelect
              id={`${id}-${field}`}
              label={label}
              options={models.choices.orchestrator[field]}
              current={next?.[field] ?? null}
              onPick={(index) => pick("orchestrator", field, index)}
              disabledReason={next ? savingReason : UNREADABLE_REASON}
              unknownLabel={next ? undefined : UNREADABLE_LABEL}
              labelOf={field === "model" ? mainModelLabel : undefined}
              isHidden={field === "model" ? (value) => isAboveCeiling(value, ceiling) : undefined}
              hiddenWords={aboveCeilingWords(ceiling)}
            />
          </Fragment>
        ))}
      </div>
      <p className={styles.hint}>{MAIN_REASON}</p>
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </section>
  );
}
