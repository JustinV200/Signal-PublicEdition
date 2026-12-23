// What the header's usage readout shows (ds1 3.2, plan D4), as data: `Usage
// off` in words while the usage tool is switched off, `Usage not read yet`
// before the first read, nothing with no window ticked, else each ticked
// window's percent (`--` when unknown or past its reset) and the 5-hour
// window's reset time. Pure, so every state is tested without a page.
import type { ToolSwitchRow, UsageInfo, UsageWindow, UsageWindowName } from "../../api";
import { formatClock, formatRelative, toMs } from "../../time";
import { noReadingShort, noReadingTitle, sourceWords } from "./readingWords";

const USAGE_TOOL = "usage";
const OFF_TITLE = "The usage tool is switched off in Settings > Tools";
const NOT_SET_UP_TITLE = "The usage tool isn't set up: Settings > Tools has its Set up";
const UNREAD_TITLE = "The usage tool hasn't written its numbers yet";

/** One window's part: `5-hour 42% · resets 14:10`, or `week --`. */
export interface WindowPart {
  name: UsageWindowName;
  label: string;
  /** Whole percent used; null when unknown or already reset. */
  pct: number | null;
  /** The reset clock (the 5-hour window only); null otherwise. */
  resets: string | null;
}

export type UsageView =
  | { kind: "hidden" }
  | { kind: "words"; text: string; title: string }
  | { kind: "windows"; windows: WindowPart[]; title: string };

const LABELS: Readonly<Record<UsageWindowName, string>> = { fiveHour: "5-hour", sevenDay: "week" };

/** The window's part at `now`; a window the server dropped or that reset since reads `--`. */
function windowPart(name: UsageWindowName, window: UsageWindow | null, now: number): WindowPart {
  const isKnown = window !== null && toMs(window.resetsAt) > now;
  return {
    name,
    label: LABELS[name],
    pct: isKnown ? Math.round(window.usedPct) : null,
    resets: isKnown && name === "fiveHour" ? formatClock(window.resetsAt) : null,
  };
}

/** The tooltip: the full sentence, e.g. `Claude usage: 5-hour 42% (resets 14:10) · week 18%`. */
function fullSentence(windows: WindowPart[]): string {
  const parts = windows.map((part) => {
    const pct = part.pct === null ? "--" : `${part.pct}%`;
    return part.resets ? `${part.label} ${pct} (resets ${part.resets})` : `${part.label} ${pct}`;
  });
  return `Claude usage: ${parts.join(" · ")}`;
}

export interface UsageInputs {
  /** The `tasks` event's usage block; null before the first read. */
  usage: UsageInfo | null;
  /** The switch rows; null before the first read (then the tool counts as on). */
  rows: readonly ToolSwitchRow[] | null;
  /** The windows ticked in Advanced > Header usage. */
  shown: readonly UsageWindowName[];
  now: number;
}

/** What the readout shows for `inputs`. */
export function usageView({ usage, rows, shown, now }: UsageInputs): UsageView {
  const tool = rows?.find((row) => row.id === USAGE_TOOL);
  if (tool && !tool.setUp)
    return { kind: "words", text: "Usage not set up", title: NOT_SET_UP_TITLE };
  if (tool && !tool.active) return { kind: "words", text: "Usage off", title: OFF_TITLE };
  if (shown.length === 0) return { kind: "hidden" };
  if (!usage) return { kind: "words", text: "Usage not read yet", title: UNREAD_TITLE };
  const windows = shown.map((name) =>
    windowPart(name, name === "fiveHour" ? usage.fiveHour : usage.sevenDay, now),
  );
  const last = usage.lastReading;
  if (windows.every((part) => part.pct === null))
    return { kind: "words", text: noReadingShort(last, now), title: noReadingTitle(last, now) };
  const from = last?.at
    ? ` · reading ${formatRelative(last.at, now)} from the ${sourceWords(last.source)}`
    : "";
  return { kind: "windows", windows, title: fullSentence(windows) + from };
}
