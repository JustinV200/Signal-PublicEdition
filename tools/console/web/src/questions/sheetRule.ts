// When the dock shows the strip in place of the dialog. On the phone the sheet lies over the
// tab, approval cards included, so a room's question never opens there by itself.
import type { Question } from "../api";

interface StripInput {
  isPhone: boolean;
  /** Hide or Esc was used. */
  isHidden: boolean;
  /** The questions the owner tapped Show for. */
  shownIds: readonly string[];
}

/** Whether `first`, the question next in line, shows as its strip only. */
export function isStripOnly(first: Question | undefined, input: StripInput): boolean {
  const { isPhone, isHidden, shownIds } = input;
  return isHidden || (isPhone && Boolean(first?.room) && !shownIds.includes(first!.id));
}
