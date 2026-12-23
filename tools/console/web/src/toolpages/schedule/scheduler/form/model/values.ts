// Small value helpers the form's model and sections share: text boxes to the numbers the
// scheduler takes, optional JSON keys, and select options. Pure.

/** `42` for digits, the raw text otherwise (so the scheduler words a bad value), absent when empty. */
export function numberOrText(text: string): number | string | undefined {
  const trimmed = text.trim();
  if (trimmed === "") return undefined;
  return /^\d+$/.test(trimmed) ? Number(trimmed) : trimmed;
}

/** Like `numberOrText`, but a decimal (`-2.5`) is a number too. */
export function decimalOrText(text: string): number | string | undefined {
  const trimmed = text.trim();
  if (trimmed === "") return undefined;
  return /^-?\d+(\.\d+)?$/.test(trimmed) ? Number(trimmed) : trimmed;
}

/** `{key: value}`, or nothing when the value is absent or empty text. */
export function present(key: string, value: unknown): Record<string, unknown> {
  return value === undefined || value === "" ? {} : { [key]: value };
}
