// One Tools flip, end to end but for the state it touches (ds1 5.1): sends the request
// and words what it left. Pure of React, so it is tested without a DOM; useToolSwitches
// holds the state around it.
import type { ToolSwitchRequest, ToolSwitchResult, ToolSwitchRow } from "../../../../api";
import { offNote, onNote, reloadNote } from "./switchWords";
import type { Names } from "./switchWords";

/** What a flip left: its row's note, why it failed (null when it worked), the rows it changed. */
export interface FlipOutcome {
  note: string;
  failure: unknown;
  /** The server's rows of the tools it changed; [] when it failed. */
  rows: ToolSwitchRow[];
}

/** `rows` with each of `fresh` in place of the row of its id (same order; unknown ids dropped). */
export function mergeSwitchRows(
  rows: readonly ToolSwitchRow[],
  fresh: readonly ToolSwitchRow[],
): ToolSwitchRow[] {
  const byId = new Map(fresh.map((row) => [row.id, row]));
  return rows.map((row) => byId.get(row.id) ?? row);
}

/**
 * The note a finished flip leaves (ds1 5.1): Active on names the needs turned on with it
 * (onNote with result.switched after the tool), Active off the dependents turned off with
 * it (offNote, same), Show tab `Show tab is on.` / `Show tab is off.`; an Active flip whose
 * agents couldn't be reloaded adds reloadNote's sentence after a space.
 *
 * @param body What was asked.
 * @param name The tool's display name.
 * @param result The server's answer.
 * @param names Display names by tool id, for the tools switched along with it.
 */
export function flipNote(
  body: ToolSwitchRequest,
  name: string,
  result: ToolSwitchResult,
  names: Names,
): string {
  // The tools switched along with it come after the tool itself.
  const along = result.switched.slice(1);
  let note: string;
  if (body.active === undefined) note = `Show tab is ${body.showTab ? "on" : "off"}.`;
  else note = body.active ? onNote(name, along, names) : offNote(name, along, names);
  return result.reloaded ? note : `${note} ${reloadNote(result.reloadError)}`;
}

/**
 * Sends one flip and words the outcome; never throws. A refusal or failure reads
 * `Not changed: <the server's words>` and carries the error (the hook signs out on a 401).
 *
 * @param send Posts the request (setToolSwitch).
 * @param body What to ask.
 * @param name The tool's display name.
 * @param names Display names by tool id.
 */
export async function runFlip(
  send: (body: ToolSwitchRequest) => Promise<ToolSwitchResult>,
  body: ToolSwitchRequest,
  name: string,
  names: Names,
): Promise<FlipOutcome> {
  try {
    const result = await send(body);
    return { note: flipNote(body, name, result, names), failure: null, rows: result.rows };
  } catch (failure) {
    const why = failure instanceof Error ? failure.message : String(failure);
    return { note: `Not changed: ${why}`, failure, rows: [] };
  }
}
