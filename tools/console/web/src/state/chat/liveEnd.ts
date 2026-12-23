// Whether a chat log's newest row arrived live: after the view mounted, and
// not the owner's own send. scroll's useFollow then shows a tall reply from
// its top instead of jumping to its end. Shared by the desktop Chat and the
// phone page's Chat, so both follow a reply the same way.
import { toMs } from "../../time";
import type { LocalMessage } from "../types";

/**
 * @param messages The chat rows, oldest first.
 * @param mountedAt Epoch ms the chat view mounted.
 * @returns True when the newest row is someone else's and came in after `mountedAt`.
 */
export function isLiveEnd(messages: readonly LocalMessage[], mountedAt: number): boolean {
  const newest = messages.at(-1);
  return newest !== undefined && newest.role !== "you" && toMs(newest.at) >= mountedAt;
}
