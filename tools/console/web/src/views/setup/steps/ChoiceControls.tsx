// A choice step's controls (tools/setup registry kind `choice`, e.g. the
// console's theme and High contrast): a dropdown of its options with the saved
// pick, else the step's default, preselected, and Save, which runs
// `setup apply <tool> <step> --value=<pick>`. Setup stores the pick as an
// answer a later run step names in its command.
import type { SetupStep } from "../../../api";
import { Button, Select } from "../../../ui";
import type { ButtonLook } from "../run";
import styles from "../setup.module.css";

/** What the dropdown shows: the owner's unsaved pick, else the saved one, else the default. */
export function choiceValue(step: SetupStep, draft: string): string {
  return draft || step.answer || step.defaultOption;
}

interface ChoiceControlsProps {
  step: SetupStep;
  /** The unsaved pick ("" for none), kept in the store so it outlasts leaving Setup. */
  draft: string;
  setDraft: (value: string) => void;
  /** Saves `value` as the step's answer. */
  onSave: (value: string) => void;
  /** The Save button's look from the wizard's running state. */
  saveLook: ButtonLook;
}

/** The options dropdown and Save. */
export function ChoiceControls({ step, draft, setDraft, onSave, saveLook }: ChoiceControlsProps) {
  const value = choiceValue(step, draft);
  return (
    <div className={styles.controls}>
      <Select
        id={`choice-${step.id}`}
        aria-label={step.title}
        options={step.options.map((option) => ({
          value: option.value,
          label: option.label + (option.value === step.defaultOption ? " (default)" : ""),
        }))}
        value={value}
        onChange={setDraft}
      />
      <Button primary={step.status !== "done"} onClick={() => onSave(value)} {...saveLook}>
        Save
      </Button>
      {step.answer && <span className={styles.note}>saved: {step.answer}</span>}
    </div>
  );
}
