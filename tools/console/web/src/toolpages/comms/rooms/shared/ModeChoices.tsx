// The four modes as radios, each with its one-line explanation (spec 5 item 2).
import { useId } from "react";
import type { ReactNode } from "react";
import type { RoomMode } from "../../../../api/rooms";
import { look, MODE_LINES, MODE_NAMES, MODES } from "../../../../rooms";
import styles from "./shared.module.css";

export function ModeChoices(props: {
  value: RoomMode;
  onChange(mode: RoomMode): void;
  /** Marks the room's mode with the word `current`. */
  current?: RoomMode;
  /** Greys every row, the reason shown under the group. */
  offReason?: string;
}): ReactNode {
  const { value, onChange, current, offReason } = props;
  const name = useId();
  return (
    <fieldset className={styles.modes}>
      <legend>Mode</legend>
      <div className={look.choices}>
        {MODES.map((mode) => (
          <label key={mode} className={`${look.choice} ${offReason ? styles.off : ""}`}>
            <input
              type="radio"
              name={name}
              checked={mode === value}
              aria-disabled={offReason ? true : undefined}
              onChange={() => {
                if (!offReason) onChange(mode);
              }}
            />
            <span>
              <strong>{MODE_NAMES[mode]}</strong>
              {mode === current && <span> · current</span>}
              <span className={look.hint}> · {MODE_LINES[mode]}</span>
            </span>
          </label>
        ))}
      </div>
      {offReason && <p className={look.reason}>{offReason}</p>}
    </fieldset>
  );
}
