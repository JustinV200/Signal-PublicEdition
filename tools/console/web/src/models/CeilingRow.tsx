// Settings > Models, "Highest model agents may use": one picker over [no limit, haiku, sonnet,
// opus, fable], its note under it, and a cross line (words, not colour) while the ceiling file
// is unreadable and agents are capped at sonnet. A pick acts directly (POST /api/models).
import { useId } from "react";
import type { ModelsState } from "../api";
import { CEILING_LABEL, CEILING_NOTE, CEILING_UNREADABLE, NO_LIMIT_LABEL } from "./modelWords";
import { PickSelect } from "./PickSelect";
import { Line, settingsStyles as styles } from "./settings";
import { usePick } from "./usePick";

/** The ceiling group; nothing from a server without a ceiling. */
export function CeilingRow({ models }: { models: ModelsState }) {
  const id = useId();
  const { pick, problem, savingReason } = usePick();
  const ceiling = models.agents;
  const options = models.choices.agents?.ceiling;
  if (!ceiling || !options) return null;
  return (
    <section className={styles.group} aria-labelledby={`${id}-title`}>
      <h3 id={`${id}-title`}>{CEILING_LABEL}</h3>
      <div className={styles.pick}>
        <PickSelect
          id={id}
          label={CEILING_LABEL}
          options={options}
          current={ceiling.ceiling}
          onPick={(index) => pick("agents", "ceiling", index)}
          disabledReason={savingReason}
          labelOf={(value) => value ?? NO_LIMIT_LABEL}
        />
        <p className={styles.hint}>{CEILING_NOTE}</p>
      </div>
      {ceiling.unreadable && (
        <Line shape="cross" role="status">
          {CEILING_UNREADABLE}
        </Line>
      )}
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </section>
  );
}
