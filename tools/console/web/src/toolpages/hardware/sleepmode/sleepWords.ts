// The Sleep mode page's words (ds6 spec 3): the tab's, the big state's, the screens and lights
// rows, the Sleep now question. Pure: times come in as ISO text and `now` as a parameter.
import { formatClock, toMs } from "../../../time";
import { parseSleepView } from "./parse";
import type { Screen, SleepAdvancedData, SleepData } from "./parse";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MS_PER_MINUTE = 60_000;
const MINUTES_PER_HOUR = 60;
// What the wake's restore line in `lighting` starts with (sleepmode's `OpenRGB loaded the ...`).
const RESTORE_PREFIX = "OpenRGB loaded";
const NO_WAKE_HINT = "no wake time: say good morning, press Wake, or touch the mouse or keyboard";
// sleepmode's `_METHOD_TEXT`, by the method ids `status --json` carries.
const METHOD_WORDS: Record<string, string> = {
  "ddc-off": "powered off over DDC/CI",
  "black-window": "black window",
  "night-sky": "night sky",
};

/** `22:40 Mon 15 Dec`, in local time (the CLI's own stamp). */
export function formatStamp(at: string): string {
  const date = new Date(toMs(at));
  return `${formatClock(at)} ${WEEKDAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

/** `in 8 h 20 m`, `in 20 m`, or `due now` when the time is here. */
function untilWords(ms: number): string {
  const minutes = Math.max(0, Math.round(ms / MS_PER_MINUTE));
  if (minutes === 0) return "due now";
  const hours = Math.floor(minutes / MINUTES_PER_HOUR);
  const rest = minutes % MINUTES_PER_HOUR;
  if (hours === 0) return `in ${rest} m`;
  return `in ${hours} h${rest ? ` ${rest} m` : ""}`;
}

/** The tab's words: `on until 07:00` or `on`, plus ` · keeper down`; "" while awake or unread. */
export function sleepTabWords(raw: unknown): string {
  const view = parseSleepView(raw);
  if (!view?.isAsleep) return "";
  const on = view.wakeAt ? `on until ${formatClock(view.wakeAt)}` : "on";
  return view.isKeeperRunning ? on : `${on} · keeper down`;
}

/** Sleep mode was never used: awake, with no sleep or wake on record. */
export function isNeverUsed(view: SleepData): boolean {
  return !view.isAsleep && view.since === null && view.wokeAt === null;
}

/** The big state: whether it is on, its title and the small line under it. */
export function stateWords(
  view: SleepData,
  now: number,
): { isOn: boolean; title: string; line: string } {
  const since = view.since ? `since ${formatStamp(view.since)}` : "";
  if (view.isAsleep) {
    const until = view.wakeAt
      ? `until ${formatStamp(view.wakeAt)} (${untilWords(toMs(view.wakeAt) - now)})`
      : NO_WAKE_HINT;
    return {
      isOn: true,
      title: "Sleep mode is on",
      line: [until, since].filter(Boolean).join(" · "),
    };
  }
  const woke = view.wokeAt ?? view.since;
  if (isNeverUsed(view) || !woke) {
    return { isOn: false, title: "Sleep mode is off", line: "it hasn't been used yet" };
  }
  const by = view.wokeBy ? `, woken by ${view.wokeBy}` : "";
  return { isOn: false, title: "Sleep mode is off", line: `since ${formatStamp(woke)}${by}` };
}

/** A SCREENS row: the key, whether it is the projector, the method in words and the detail. */
export interface ScreenRow {
  key: string;
  isProjector: boolean;
  method: string;
  detail: string;
}

/** One row per display; the key is the friendly name, else the device name. */
export function screenRows(screens: readonly Screen[]): ScreenRow[] {
  return screens.map((screen) => ({
    key: screen.friendlyName || screen.deviceName,
    isProjector: screen.isProjector,
    // An unknown method shows as given.
    method: METHOD_WORDS[screen.method] ?? screen.method,
    detail: screen.detail,
  }));
}

/** An RGB LIGHTS row. `title` is a tooltip; `isWarn` makes it a `!` line. */
export interface LightRow {
  label: string;
  text: string;
  title?: string;
  isWarn?: boolean;
}

function fileName(path: string): string {
  return path.split(/[\\/]/).pop() || path;
}

function nowRow(view: SleepData): LightRow {
  const clock = view.wokeAt ? formatClock(view.wokeAt) : null;
  if (view.isAsleep) {
    return {
      label: "Now",
      text: `off ${view.since ? `since ${formatClock(view.since)} ` : ""}(sleep mode)`,
    };
  }
  if (isNeverUsed(view)) return { label: "Now", text: "on · untouched so far" };
  const restore = view.lighting.find((line) => line.startsWith(RESTORE_PREFIX));
  const atWake = clock ? `at the wake, ${clock}` : "at the wake";
  return { label: "Now", text: `on · ${restore ? `${restore} ${atWake}` : `restored ${atWake}`}` };
}

/** The RGB LIGHTS rows, in order: In sleep mode, OpenRGB, Now, Last sleep. */
export function lightRows(view: SleepData): LightRow[] {
  const { lights } = view;
  const rows: LightRow[] = [
    {
      label: "In sleep mode",
      text: lights.isEnabled
        ? "off, back on at wake (Lights is On in Settings)"
        : "left alone (Lights is Off in Settings)",
    },
    lights.isFound
      ? {
          label: "OpenRGB",
          text: `found · ${fileName(lights.openrgbPath)}`,
          title: lights.openrgbPath,
        }
      : {
          label: "OpenRGB",
          text: `! not found at ${lights.openrgbPath} · the lights are left alone; install it or set its path in Settings`,
          isWarn: true,
        },
  ];
  if (lights.isEnabled && lights.isFound) rows.push(nowRow(view));
  const lastSleep = view.lighting.filter((line) => !line.startsWith(RESTORE_PREFIX));
  lastSleep.forEach((text, index) => rows.push({ label: index === 0 ? "Last sleep" : "", text }));
  return rows;
}

/** The Sleep now question, naming the wake time only when there is one. */
export function confirmQuestion(wakeText: string): string {
  const until = wakeText ? ` until ${wakeText}` : "";
  return `Turn sleep mode on${until}? Every screen goes dark, the lights go off and the projector, if you have one, shows the night sky. After 5 s any key or mouse move wakes it.`;
}

/** The args Sleep now sends: the trimmed wake time, or none. */
export function sleepOnArgs(wakeText: string): { wakeAt: string } | undefined {
  const text = wakeText.trim();
  return text ? { wakeAt: text } : undefined;
}

/** The Advanced block's three computed lines. */
export function advancedWords(extra: SleepAdvancedData): {
  wakeTask: string;
  keeper: string;
  projectorSource: string;
} {
  const wakeTask =
    extra.isAsleep && extra.wakeAt
      ? `set for ${formatStamp(extra.wakeAt)} · Signal sleep mode wake`
      : "none · set when a sleep has a wake time";
  let keeper = "not running (nothing to keep while awake)";
  if (extra.isAsleep) {
    keeper = extra.isKeeperRunning
      ? "running · holds the PC awake and watches for input"
      : "not running";
  }
  const projectorSource =
    extra.projectorMatchFrom === "whiteboard.toml"
      ? "the whiteboard's display.name_match"
      : "the default";
  return { wakeTask, keeper, projectorSource };
}
