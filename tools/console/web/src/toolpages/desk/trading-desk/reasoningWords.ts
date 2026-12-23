// The words of a position's reasoning (ds5 1): the one-line reason and the sections of the
// `More reasoning` panel. Pure: the component only lays them out. Every text is the daemon's
// (already cleaned there and in the provider) and is shown as text.
import type { Book, Position, Reasoning } from "./parse";

const NOT_STATED = "not stated";
const NOT_RECORDED = "not recorded for this trade";
const SUMMARISED_LABEL = "summarised later";
const SUMMARISED_NOTE =
  "Catalyst, thesis, risks, exit plan and sizing were summarised later from the stored thesis by a small model.";
const OLD_NOTE = "This trade's thesis predates these fields and hasn't been summarised yet.";
const PERCENT = 100;

/** One labelled section of the More reasoning panel. */
export interface ReasoningRow {
  label: string;
  text: string;
}

/** The line under a position, and the label after it ("summarised later" or null). */
export function reasoningLine(r: Reasoning): { line: string; label: string | null } {
  return { line: r.line, label: r.by === "summarised" ? SUMMARISED_LABEL : null };
}

/** The panel's note: who wrote the fields, in words; null for the decider. */
export function reasoningNote(r: Reasoning): string | null {
  if (r.by === "summarised") return SUMMARISED_NOTE;
  return r.by === "none" ? OLD_NOTE : null;
}

/** `4.6`, `5`: up to one decimal, no trailing `.0`. */
function gainText(gainPct: number): string {
  return String(Math.round(gainPct * 10) / 10);
}

/** `Expected gain 5% at 70% odds over 2 days.`, or "" when the numbers aren't there. */
function oddsSentence(r: Reasoning): string {
  if (r.expectedGainPct === null || r.probability === null) return "";
  const odds = Math.round(r.probability * PERCENT);
  const horizon = r.horizon ? ` over ${r.horizon}` : "";
  return `Expected gain ${gainText(r.expectedGainPct)}% at ${odds}% odds${horizon}.`;
}

/** `text`, or "not stated" when it is empty. */
const orNotStated = (text: string): string => text || NOT_STATED;

/** `base`, then ` · extra` when there is an extra. */
const withExtra = (base: string, extra: string): string => (extra ? `${base} · ${extra}` : base);

/** The panel's sections, in order. */
export function reasoningRows(
  position: Position,
  r: Reasoning,
  book: Pick<Book, "name" | "preset">,
): ReasoningRow[] {
  const thesis = [r.why, oddsSentence(r)].filter(Boolean).join(" ");
  const own = `${r.rationale || "none stored"}${r.pricedIn ? ` Priced in: ${r.pricedIn}` : ""}`;
  return [
    { label: "Catalyst", text: orNotStated(r.catalyst) },
    { label: "Thesis", text: orNotStated(thesis) },
    { label: "Risks", text: orNotStated(r.risks) },
    {
      label: "Exit plan",
      text: withExtra(
        `target ${position.target ?? "none"} · stop ${position.stop ?? "none"}`,
        r.exitPlan,
      ),
    },
    { label: "Sizing", text: withExtra(`qty ${position.qty ?? "?"}`, r.sizing) },
    {
      label: "Sources",
      text: `started by ${r.tradeSource || "unknown"} (the desk's tag for what set it off)`,
    },
    { label: "Book", text: `${book.name} · ${book.preset}` },
    { label: "Decider's own words", text: own },
    { label: "Reviewer's verdict", text: r.reviewNote || NOT_RECORDED },
  ];
}
