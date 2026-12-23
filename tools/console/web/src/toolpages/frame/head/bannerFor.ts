// Which attention banner a page shows (ds3 frame spec 3.2): the first that applies,
// in the order Down, not added to Claude Code, Not set up, Off (Down goes by the check's own
// state, so it shows even for a tool that is also not added). The spec's table lists Off
// before Not set up; this order is deliberate: a tool that isn't set up has no switches, so
// Off can't be true of it and the Switches row already says so. Not set up and Off
// also come from the shell's own D5 state, so they show before any status read.
import type { ToolHealth } from "../../../api";
import { shownHealth } from "../../../views/setup";
import type { ToolPageState } from "../..";

export type BannerKind = "down" | "notWired" | "notSetUp" | "off";

/**
 * The banner for a tool, or null when it needs nothing.
 *
 * @param state The shell's D5 state for the tool.
 * @param row The tool's check row; null before the first status read.
 */
export function bannerFor(state: ToolPageState, row: ToolHealth | null): BannerKind | null {
  const shown = row ? shownHealth(row) : null;
  // A stopped tool's check failing is expected, so Down and not-added only show while it's on.
  const isLive = state.setUp && state.active;
  if (isLive && row?.state === "down") return "down";
  if (isLive && shown === "not_wired") return "notWired";
  if (!state.setUp || shown === "not_set_up") return "notSetUp";
  if (!state.active || shown === "off") return "off";
  return null;
}
