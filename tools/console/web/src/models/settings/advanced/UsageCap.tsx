// Advanced, "Claude usage": when Signal stops starting work on Claude. A percent has its own
// Save, so choosing it saves nothing until then.
import { useId, useState } from "react";
import type { FormEvent } from "react";
import type { ModelSettings } from "../../../api";
import { Button } from "../../../ui";
import { Line } from "../Line";
import styles from "../settings.module.css";
import type { SaveChoice } from "../useChoices";
import { useSave } from "../useSave";

type Kind = "usual" | "percent" | "none";
export const PERCENT_WORDS = "Type a whole number from 1 to 100.";
const KIND_WORDS: Record<Kind, string> = {
  usual: "the usual limits",
  percent: "a percent",
  none: "no cap",
};
const CHOICES: readonly [Kind, string, string?][] = [
  ["usual", "The usual limits"],
  ["percent", "Stop at a percent"],
  ["none", "No cap", "Runs until a window is fully used."],
];

const kindOf = (cap: ModelSettings["usageCap"]): Kind =>
  cap === null ? "usual" : cap === "none" ? "none" : "percent";

export function UsageCap({ cap, save }: { cap: ModelSettings["usageCap"]; save: SaveChoice }) {
  const id = useId();
  const { run, problem, isSaving } = useSave();
  const [isTyping, setIsTyping] = useState(false);
  const [text, setText] = useState<string | null>(null);
  const [isBad, setIsBad] = useState(false);
  const saved = kindOf(cap);
  const kind = isTyping ? "percent" : saved;
  const still = typeof cap === "number" ? `${cap}%` : KIND_WORDS[saved];
  const percent = text ?? (typeof cap === "number" ? String(cap) : "");

  // After a save the field follows the stored value; a refused one keeps what was typed.
  const saveCap = async (value: number | "none" | null) => {
    if (!(await run(() => save("usage_cap", value), still))) return;
    setText(null);
    setIsTyping(false);
  };
  const choose = (next: Kind) => {
    setIsBad(false);
    setIsTyping(next === "percent");
    if (next !== "percent" && !isSaving) void saveCap(next === "none" ? "none" : null);
  };
  const savePercent = (event?: FormEvent) => {
    event?.preventDefault();
    const value = Number(percent);
    const isWhole = /^\d+$/.test(percent.trim()) && value >= 1 && value <= 100;
    setIsBad(!isWhole);
    if (isWhole) void saveCap(value);
  };

  return (
    <fieldset className={styles.group}>
      <legend>Claude usage</legend>
      <p className={styles.hint}>
        When Signal stops starting work on Claude. It counts the 5-hour and the weekly window,
        whichever is higher.
      </p>
      {CHOICES.map(([key, name, says]) => (
        <label key={key} className={styles.choice}>
          <input
            type="radio"
            name="usage-cap"
            checked={kind === key}
            onChange={() => choose(key)}
          />
          <span>
            <b>{name}</b>
            {says && <span className={styles.says}>{says}</span>}
          </span>
        </label>
      ))}
      {kind === "percent" && (
        <form className={styles.capRow} onSubmit={savePercent} noValidate>
          <label htmlFor={id}>Percent, 1 to 100</label>
          <input
            id={id}
            className={`${styles.input} ${styles.short}`}
            inputMode="numeric"
            value={percent}
            onChange={(event) => setText(event.target.value)}
          />
          <Button onClick={() => savePercent()}>Save</Button>
        </form>
      )}
      {(isBad || problem) && (
        <Line shape="cross" role="alert">
          {isBad ? PERCENT_WORDS : (problem ?? "")}
        </Line>
      )}
    </fieldset>
  );
}
