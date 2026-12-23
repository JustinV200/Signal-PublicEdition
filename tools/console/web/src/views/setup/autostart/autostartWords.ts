// How an autostart row reads: the state as a mark and a word ("On", "Off",
// "Not set up"), never colour alone, what starts the task, whether it runs
// now, and the button that flips it.
import type { AutostartState, AutostartTask } from "../../../api";
import type { HealthItem, HealthTone } from "../health";
import type { MarkShape } from "../../../ui";

const LOOKS: Record<AutostartState, { mark: MarkShape; label: string; tone: HealthTone }> = {
  on: { mark: "disc", label: "On", tone: "ok" },
  off: { mark: "ring", label: "Off", tone: "off" },
  missing: { mark: "dashedRing", label: "Not set up", tone: "off" },
};

// The CLI's trigger kinds in words; an unknown one shows as it is.
const TRIGGER_WORDS: Record<string, string> = {
  logon: "starts at logon",
  daily: "runs daily",
  interval: "runs every few minutes",
};

/** The row's health-list item (key: the tool id). */
export function autostartItem(task: AutostartTask): HealthItem {
  const { tone, ...look } = LOOKS[task.state];
  const when = TRIGGER_WORDS[task.trigger] ?? task.trigger;
  return {
    key: `autostart-${task.tool}`,
    name: task.name,
    look,
    tone,
    words: task.running ? `${when} · running now` : when,
    note: task.task,
    fix: "",
    command: "",
  };
}

/** The button's label: what a click does. */
export function toggleLabel(state: AutostartState): string {
  if (state === "on") return "Turn off";
  return state === "off" ? "Turn on" : "Set up and turn on";
}
