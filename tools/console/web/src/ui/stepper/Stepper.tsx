// A number with minus and plus buttons (jobs per run, agents at once). The buttons go off at the
// bounds and say so in words; the value is text beside them, so nothing rests on the buttons'
// look alone. The label is the group's name for screen readers.
import { Button } from "../Button";
import { clampStep } from "./clampStep";
import styles from "./stepper.module.css";

export interface StepperProps {
  label: string;
  value: number;
  bounds: [number, number];
  onChange: (value: number) => void;
  /** Why it can't be used now. */
  offReason?: string;
  /**
   * The reasons are tooltips and descriptions only, and the buttons keep focus while off: for
   * one that saves on each press, so nothing moves under the pointer.
   */
  isSteady?: boolean;
}

/** The stepper; `onChange` gets a value already inside the bounds. */
export function Stepper({
  label,
  value,
  bounds,
  onChange,
  offReason,
  isSteady = false,
}: StepperProps) {
  const [min, max] = bounds;
  const step = (delta: number, sign: string, isAtEnd: boolean, end: string) => {
    const reason = offReason ?? (isAtEnd ? end : undefined);
    return (
      <Button
        {...(isSteady ? { offReason: reason } : { disabledReason: reason })}
        onClick={() => onChange(clampStep(value, delta, bounds))}
      >
        {sign}
      </Button>
    );
  };
  return (
    <div className={styles.stepper} role="group" aria-label={label}>
      {step(-1, "−", value <= min, `at least ${min}`)}
      <output className={styles.value} aria-label={`${label}: ${value}`}>
        {value}
      </output>
      {step(1, "+", value >= max, `at most ${max}`)}
    </div>
  );
}
