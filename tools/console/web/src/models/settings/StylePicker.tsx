// Settings > Models, "Style": how Signal leans when it picks a model. A pick saves at once.
import type { ModelStyle } from "../../api";
import { Line } from "./Line";
import styles from "./settings.module.css";
import type { SaveChoice } from "./useChoices";
import { useSave } from "./useSave";

const STYLES: readonly [ModelStyle, string, string][] = [
  ["best", "Best", "Opus for almost everything, whatever it uses. Fable only when you name it."],
  [
    "balanced",
    "Balanced",
    "Strong models for planning, hard work and reviews, cheaper ones for the rest. The default.",
  ],
  [
    "saver",
    "Saver",
    "Smaller models first, and a local one for building once one has passed a trial. Reviews are never weaker than the work they check.",
  ],
];

export function StylePicker({ style, save }: { style: ModelStyle; save: SaveChoice }) {
  const { run, problem, isSaving } = useSave();
  const current = STYLES.find(([key]) => key === style)?.[1];
  return (
    <fieldset className={styles.group}>
      <legend>Style</legend>
      <p className={styles.hint}>Signal picks a model for each job. This says how it leans.</p>
      {STYLES.map(([key, name, says]) => (
        <label key={key} className={styles.choice}>
          <input
            type="radio"
            name="model-style"
            value={key}
            checked={style === key}
            onChange={() => !isSaving && void run(() => save("style", key), current)}
          />
          <span>
            <b>{name}</b>
            <span className={styles.says}>{says}</span>
          </span>
        </label>
      ))}
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </fieldset>
  );
}
