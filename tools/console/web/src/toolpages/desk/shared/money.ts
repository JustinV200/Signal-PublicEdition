// Money and percents as the desk pages write them: text, two decimals, en-US grouping, and a
// gain or loss always carries its sign (`+$312.40`, `-$52.00`), so no colour is needed to
// tell them apart. Values arrive as decimal strings; one that isn't a number is shown as it came.
const MONEY_DIGITS = 2;

const grouped = (value: number, digits: number) =>
  new Intl.NumberFormat("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(Math.abs(value));

/** The number in `text`, or null when it isn't one. */
export function toNumber(text: string | null): number | null {
  if (text === null || text.trim() === "") return null;
  const value = Number(text);
  return Number.isFinite(value) ? value : null;
}

/** `$10,312.40`. */
export function money(text: string | null): string {
  const value = toNumber(text);
  if (value === null) return text ?? "";
  return `${value < 0 ? "-" : ""}$${grouped(value, MONEY_DIGITS)}`;
}

/** `+$312.40`, `-$52.00` or `+$0.00`: always signed. */
export function signedMoney(value: number): string {
  return `${value < 0 ? "-" : "+"}$${grouped(value, MONEY_DIGITS)}`;
}

/** `+3.12%` (two decimals unless `digits` says otherwise): always signed. */
export function signedPct(value: number, digits = MONEY_DIGITS): string {
  return `${value < 0 ? "-" : "+"}${grouped(value, digits)}%`;
}

/** A decimal string as signed money; the text as it came when it isn't a number. */
export function signedMoneyText(text: string | null): string {
  const value = toNumber(text);
  return value === null ? (text ?? "") : signedMoney(value);
}
