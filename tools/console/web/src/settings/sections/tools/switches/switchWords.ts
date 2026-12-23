// The words of Settings > Tools' switches (ds1 5.1): the question before turning off a
// tool others need, the decision to ask first, and the note a flip leaves under its row. Pure, so they're tested alone.

import type { ToolSwitchRequest, ToolSwitchRow } from "../../../../api";

/** Display names by tool id. */
export type Names = ReadonlyMap<string, string>;

function nameOf(id: string, names: Names): string {
  return names.get(id) ?? id;
}

/** `A`, `A and B`, `A, B and C`. */
export function joinNames(list: readonly string[]): string {
  if (list.length < 2) return list.join("");
  return `${list.slice(0, -1).join(", ")} and ${list.at(-1)}`;
}

/**
 * The question under a row: `Turning Vault off also stops Job hunt and Browser, which need it.`
 * `tool` is the display name, as in offNote and onNote; `dependents` are ids, named through `names`.
 */
export function offQuestion(tool: string, dependents: readonly string[], names: Names): string {
  const who = dependents.map((id) => nameOf(id, names));
  return `Turning ${tool} off also stops ${joinNames(who)}, which ${
    who.length === 1 ? "needs" : "need"
  } it.`;
}

/** What flipping Active asks for: a question first, or the request to send. */
export type ActivePlan = { question: string[] } | { request: ToolSwitchRequest };

/**
 * Decides a flip of Active. Turning off a tool others need only asks (`question` lists the
 * dependents): `withDependents` is never sent until the owner answers. On also turns on the
 * tools it needs (`withNeeds`; setup refuses without it).
 */
export function planActive(
  row: Pick<ToolSwitchRow, "id" | "dependents">,
  isOn: boolean,
): ActivePlan {
  if (!isOn && row.dependents.length > 0) return { question: [...row.dependents] };
  return { request: { tool: row.id, active: isOn, ...(isOn ? { withNeeds: true } : {}) } };
}

/** The first answer's label: `Turn off both` for one dependent, else `Turn off all 3`. */
export function turnOffAllLabel(dependentCount: number): string {
  return dependentCount === 1 ? "Turn off both" : `Turn off all ${dependentCount + 1}`;
}

/** The note after Active was turned off; `alongside` lists the dependents turned off with it. */
export function offNote(tool: string, alongside: readonly string[], names: Names): string {
  if (alongside.length === 0) {
    return `${tool} is off: its processes stopped and agents can't call it. Settings and data are kept.`;
  }
  return `${joinNames([tool, ...alongside.map((id) => nameOf(id, names))])} are off.`;
}

/** The note after Active was turned on; `along` lists the needs turned on with it. */
export function onNote(tool: string, along: readonly string[], names: Names): string {
  if (along.length === 0) return `${tool} is on again with the same settings.`;
  const who = along.map((id) => nameOf(id, names));
  return `Also turned on ${joinNames(who)}, which ${tool} needs.`;
}

/** Said after a flip when the daemon couldn't reload the agents. */
export function reloadNote(reason: string): string {
  const why = reason ? `: ${reason}` : "";
  return `Agents couldn't be reloaded${why}. They keep their old tools until they restart.`;
}
