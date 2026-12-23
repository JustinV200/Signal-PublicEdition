// On a normal model's row: whether new agents get it or its pinned abliterated version.
import { useId } from "react";
import type { CatalogModel } from "../../../api";
import { Line } from "../Line";
import styles from "../settings.module.css";
import type { SaveChoice } from "../useChoices";
import { useSave } from "../useSave";

export const MOVE_HINT =
  "Agents already running keep theirs. To move one, use its model button on Home: it restarts from notes.";
export const PIN_AGAIN = "Abliterated can't be chosen: its file has to be pinned again first.";

interface VariantChoiceProps {
  /** The normal model. */
  model: CatalogModel;
  /** The abliterated model whose pin names it. */
  other: CatalogModel;
  isOn: boolean;
  /** Why no local agent can run here at all, or null. */
  cantRun: string | null;
  save: SaveChoice;
}

export function VariantChoice({ model, other, isOn, cantRun, save }: VariantChoiceProps) {
  const id = useId();
  const { run, problem, isSaving } = useSave();
  const isAvailable = other.pin?.state === "pinned";
  const choose = (use: string | null) => {
    if (isSaving) return;
    const stillOn = isOn ? "Abliterated" : "Normal";
    void run(() => save("variant", { normal: model.ref, use }), stillOn);
  };
  const radio = (words: string, use: string | null, isChecked: boolean, isOff = false) => (
    <label className={styles.variantOption}>
      <input
        type="radio"
        name={id}
        checked={isChecked}
        disabled={isOff}
        onChange={() => choose(use)}
      />{" "}
      {words}
    </label>
  );
  return (
    <fieldset className={styles.variant}>
      <legend>Version new agents get</legend>
      {radio("Normal", null, !isOn)}
      {radio("Abliterated", other.ref, isOn, !isAvailable)}
      <p className={styles.hint}>{isAvailable ? MOVE_HINT : PIN_AGAIN}</p>
      {cantRun && <p className={styles.hint}>{cantRun}</p>}
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </fieldset>
  );
}
