// What a settings save says and keeps (ds3 frame spec 3.7), as pure functions: the
// result lines in words, and which typed drafts survive a save (the saved ones are
// dropped so setup's stored value shows; a refused one keeps what was typed).
import type { SettingsSaveResult } from "../../../api";

/** One line under the buttons; `tone` only picks its mark and weight. */
export interface ResultLine {
  tone: "ok" | "bad" | "quiet";
  text: string;
}

const plural = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`;

/**
 * The result lines: what saved (or re-ran), how many values were refused, refusals for
 * ids that have no field here, and the placeholders still left.
 *
 * @param fieldIds The ids that have a field on this form (their refusals show under them).
 */
export function resultLines(
  result: SettingsSaveResult,
  fieldIds: ReadonlySet<string>,
): ResultLine[] {
  const { set, errors, reruns, placeholdersLeft } = result;
  const refused = Object.entries(errors);
  const reran = Object.values(reruns);
  const lines: ResultLine[] = [];
  if (set.length > 0) {
    const text =
      reran.length > 0
        ? `Saved. Re-ran: ${reran.join(", ")}.`
        : `Saved ${plural(set.length, "setting", "settings")}.`;
    lines.push({ tone: "ok", text });
  }
  if (refused.length > 0) {
    lines.push({
      tone: "bad",
      text: `Not saved: ${plural(refused.length, "value", "values")} refused`,
    });
  }
  for (const [id, why] of refused) {
    if (!fieldIds.has(id)) lines.push({ tone: "bad", text: `${id}: ${why}` });
  }
  if (placeholdersLeft.length > 0) {
    lines.push({ tone: "quiet", text: `Placeholders left: ${placeholdersLeft.join(", ")}` });
  }
  return lines;
}

/** The typed drafts that remain after a save: everything but the ids that saved. */
export function draftsAfterSave(
  typed: Readonly<Record<string, string>>,
  saved: readonly string[],
): Record<string, string> {
  return Object.fromEntries(Object.entries(typed).filter(([id]) => !saved.includes(id)));
}
