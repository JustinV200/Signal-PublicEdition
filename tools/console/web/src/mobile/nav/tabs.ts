// The phone page's tabs, in tab-bar order, with their labels and shapes.
// The shape is a second cue beside the word, never the only one.
import type { MarkShape } from "../../ui";

export type MobileTab = "home" | "chat" | "tasks" | "voice" | "rooms";

/** Every tab, left to right; the first is where the page opens. Rooms shows only when set up. */
export const TABS: readonly MobileTab[] = ["home", "chat", "tasks", "voice", "rooms"];

/** The word on each tab. */
export const TAB_LABELS: Record<MobileTab, string> = {
  home: "Home",
  chat: "Chat",
  tasks: "Tasks",
  voice: "Voice",
  rooms: "Rooms",
};

/** The shape drawn above each tab's word. */
export const TAB_SHAPES: Record<MobileTab, MarkShape> = {
  home: "square",
  chat: "diamond",
  tasks: "check",
  voice: "triangle",
  rooms: "hexagon",
};

/** The tab a `#v=` link or a history entry names, or Home for anything else. */
export function toMobileTab(name: unknown): MobileTab {
  return TABS.find((tab) => tab === name) ?? "home";
}
