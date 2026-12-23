// Does one row verb, by the row's source (u13b plan 2.2). Throws with the words of a refusal; the
// caller (`useRowActions`) turns that into `failed: <words>` under the row.
import {
  cancelWait,
  runToolAction,
  setupTaskAction,
  writeSchedule,
} from "../../../../../api/scheduler";
import type { ScheduleVerb } from "../../../../../api/scheduler";
import { displayName } from "../../data/rowWords";
import type { ScheduleRow } from "../../data/types";

/** Every verb a row button can run. `restore` is Set up again on a missing setup task. */
export type RowVerb = ScheduleVerb | "cancel" | "remove" | "restore";

const NO_WORDS = "the scheduler refused it without saying why";

/** Runs `verb` on `row`; resolves when it worked, throws with the words when it was refused. */
export async function performRowVerb(row: ScheduleRow, verb: RowVerb): Promise<void> {
  if (row.source === "tool") {
    if (verb === "cancel" || verb === "delete" || verb === "restore")
      throw new Error(
        `a tool's schedule takes ${verb === "restore" ? "no restore" : "Remove"} here`,
      );
    return runToolAction(row.tool ?? "", row.id, verb);
  }
  if (row.source === "setup") {
    const action = verb === "restore" ? "resume" : verb;
    if (action !== "pause" && action !== "resume" && action !== "remove")
      throw new Error(`a setup task takes no ${verb} here`);
    await setupTaskAction(row.tool ?? "", action);
    return;
  }
  if (verb === "cancel") return cancelWait(row.id);
  if (verb === "remove" || verb === "restore")
    throw new Error(`a ${row.source} row takes no ${verb}`);
  const reply = await writeSchedule(verb, row.itemId ?? row.id, displayName(row));
  if (reply.ok) return;
  throw new Error(reply.error || Object.values(reply.errors)[0] || NO_WORDS);
}
