// Which page parts the open tool page re-reads on each poll tick. A poll page re-reads its
// view and activity; an events page reads the shell's SSE state, so it polls only the
// activity, unless its provider `view` adds what the SSE slice lacks (`pollsView`).
import type { PagePartName } from "../../../api";
import type { AnyToolPage } from "../..";

/** The parts a poll page (or an events page with `pollsView`) re-reads. */
export const POLL_PARTS: readonly PagePartName[] = ["view", "activity"];
const EVENTS_POLL_PARTS: readonly PagePartName[] = ["activity"];

/** The parts `page` re-reads each tick; module constants, so the effect deps stay stable. */
export function pollPartsFor(
  page: Pick<AnyToolPage, "refresh" | "pollsView">,
): readonly PagePartName[] {
  if (page.refresh === "poll" || page.pollsView) return POLL_PARTS;
  return EVENTS_POLL_PARTS;
}
