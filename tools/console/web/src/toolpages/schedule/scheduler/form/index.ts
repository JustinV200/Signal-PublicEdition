// Public entry point of the Scheduler form: the form itself, and `canEditItem` (the list asks it
// before it offers Edit).
import type { SchedulerItem } from "../data/types";
import { draftOf } from "./model/draft";

export { ScheduleForm } from "./ScheduleForm";
export { profileFor } from "./sources";

/** Whether the form can edit `item`: time and event triggers, with a prompt, manager, skill, command or notify action. `message_agent` and unknown kinds aren't. */
export function canEditItem(item: SchedulerItem): boolean {
  return draftOf(item) !== null;
}
