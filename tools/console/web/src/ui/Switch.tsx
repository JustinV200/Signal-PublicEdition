// The console's on/off switch (High contrast, Full auto, a tool's Active):
// a button with role="switch", a track and knob, and the state in words
// beside it ("On" / "Off"), so it never rests on colour or position alone.
// Off-limits, the track gets a dashed edge and the reason shows as a tooltip.
import styles from "./switch.module.css";

export interface SwitchProps {
  /** What it switches, for screen readers (the visible label sits beside it). */
  label: string;
  isOn: boolean;
  /** Called with the new value; not called while disabled. */
  onChange: (isOn: boolean) => void;
  /** Why it can't be used now; set, it disables the switch. */
  disabledReason?: string;
  /** The ids of the words that explain it (a hint, an error), e.g. from a form's `fieldAria`. */
  "aria-describedby"?: string;
  /** Set while the form says its value is wrong. */
  "aria-invalid"?: true;
}

/** An On/Off switch that says its state in words. */
export function Switch({
  label,
  isOn,
  onChange,
  disabledReason,
  "aria-describedby": describedBy,
  "aria-invalid": isInvalid,
}: SwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={isOn}
      aria-label={label}
      aria-describedby={describedBy}
      aria-invalid={isInvalid}
      className={styles.switch}
      disabled={Boolean(disabledReason)}
      title={disabledReason}
      onClick={() => onChange(!isOn)}
    >
      <span className={styles.track}>
        <span className={styles.knob} />
      </span>
      <span className={styles.words}>{isOn ? "On" : "Off"}</span>
    </button>
  );
}
