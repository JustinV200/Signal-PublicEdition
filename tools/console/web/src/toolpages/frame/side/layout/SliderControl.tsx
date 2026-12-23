// A slider for a number setting (a layout's `slider` control): the range input, its value in
// words beside it, and a line when the saved value lies outside the slider's range. The
// draft stays the saved text until the slider moves, so a saved value past the end is never
// changed by looking at it.
import type { SliderSpec } from "./types";
import styles from "./layout.module.css";

/** Where the slider sits for `draft`, or null when draft isn't a number (the field shows a number box). */
export function sliderPosition(
  draft: string,
  spec: SliderSpec,
): { value: number; position: number; isOutside: boolean } | null {
  const value = Number(draft);
  if (draft.trim() === "" || !Number.isFinite(value)) return null;
  const position = Math.min(Math.max(value, spec.min), spec.max);
  return { value, position, isOutside: value !== position };
}

interface SliderControlProps {
  id: string;
  draft: string;
  spec: SliderSpec;
  describedBy?: string;
  onChange: (text: string) => void;
}

/** The slider for a draft; renders nothing when `sliderPosition` can't place it (callers check first). */
export function SliderControl({ id, draft, spec, describedBy, onChange }: SliderControlProps) {
  const placed = sliderPosition(draft, spec);
  if (!placed) return null;
  const words = spec.format(placed.value);
  return (
    <>
      <input
        id={id}
        type="range"
        className={styles.slider}
        min={spec.min}
        max={spec.max}
        step={spec.step}
        value={placed.position}
        aria-valuetext={words}
        aria-describedby={describedBy}
        onChange={(event) => onChange(event.target.value)}
      />
      <output htmlFor={id} className={styles.sliderValue}>
        {words}
      </output>
      {placed.isOutside && (
        <span className={styles.sectionLine}>
          outside the slider ({spec.format(spec.min)} to {spec.format(spec.max)}); moving it
          replaces it
        </span>
      )}
    </>
  );
}
