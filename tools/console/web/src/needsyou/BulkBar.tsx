// The bulk bar, shown in the head while rows are selected: `3 selected`, Done, Snooze (a
// preset and a button) and Clear. Done closes without telling any agent; the hint says so.
import { useState } from "react";
import type { SnoozePreset } from "../api";
import { Button, Select } from "../ui";
import styles from "./needsyou.module.css";
import { snoozeLabel } from "./words";

const PRESETS: readonly SnoozePreset[] = ["hour", "morning", "week"];

export interface BulkBarProps {
  count: number;
  /** Epoch ms, for the morning preset's label. */
  now: number;
  isPending: boolean;
  onDone: () => void;
  onSnooze: (preset: SnoozePreset) => void;
  onClear: () => void;
}

/** The selected rows' actions. */
export function BulkBar({ count, now, isPending, onDone, onSnooze, onClear }: BulkBarProps) {
  const [preset, setPreset] = useState<SnoozePreset>("hour");
  return (
    <div className={styles.bulk}>
      <strong>{count} selected</strong>
      <Button primary pending={isPending} onClick={onDone}>
        Done
      </Button>
      <label htmlFor="needs-snooze">Snooze</label>
      <Select
        id="needs-snooze"
        options={PRESETS.map((value) => ({ value, label: snoozeLabel(value, now) }))}
        value={preset}
        onChange={(value) => setPreset(value as SnoozePreset)}
      />
      <Button pending={isPending} onClick={() => onSnooze(preset)}>
        Snooze
      </Button>
      <Button onClick={onClear}>Clear</Button>
      <p className={styles.hint}>Done closes them without telling anyone. Undo is offered after.</p>
    </div>
  );
}
