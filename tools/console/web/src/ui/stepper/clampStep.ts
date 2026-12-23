// The stepper's one rule: a step never leaves the bounds.

/** `value + delta`, held inside `[min, max]`. */
export function clampStep(value: number, delta: number, [min, max]: [number, number]): number {
  return Math.min(max, Math.max(min, value + delta));
}
