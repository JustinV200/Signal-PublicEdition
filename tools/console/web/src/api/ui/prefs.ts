// The page's UI choices: GET and POST /api/ui/prefs (plan D2). `usageWindows`
// picks which usage windows the header shows.
import { request } from "../client";
import { isDict } from "../parseFields";

const PREFS_PATH = "/api/ui/prefs";

export type UsageWindowName = "fiveHour" | "sevenDay";

/** The usage windows in header order. */
export const USAGE_WINDOW_NAMES: readonly UsageWindowName[] = ["fiveHour", "sevenDay"];

export interface UiPrefs {
  usageWindows: UsageWindowName[];
}

/** What the server answers when nothing is saved: both windows. */
export const DEFAULT_UI_PREFS: UiPrefs = { usageWindows: [...USAGE_WINDOW_NAMES] };

/** A reply's choices; anything unknown reads as its default. */
export function parseUiPrefs(raw: unknown): UiPrefs {
  if (!isDict(raw)) return DEFAULT_UI_PREFS;
  const windows = Array.isArray(raw.usageWindows) ? raw.usageWindows : null;
  return {
    usageWindows: windows
      ? USAGE_WINDOW_NAMES.filter((name) => windows.includes(name))
      : DEFAULT_UI_PREFS.usageWindows,
  };
}

/** GET /api/ui/prefs. */
export async function getUiPrefs(): Promise<UiPrefs> {
  return parseUiPrefs(await request(PREFS_PATH));
}

/** POST /api/ui/prefs; the windows left out keep their saved value. Throws with the server's words. */
export async function saveUiPrefs(changes: Partial<UiPrefs>): Promise<UiPrefs> {
  return parseUiPrefs(await request(PREFS_PATH, changes));
}
