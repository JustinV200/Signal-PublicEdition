// The whiteboard's settings rows for the mock pages, built from setup's own schema
// (whiteboard.json) so the words, bounds and choices can't drift from the real thing. Values
// are the example config's defaults; `--wb-settings odd` bends four of them for the edge cases
// (a saved value past a slider, a key missing from its file, a value off a list).
import { readFileSync } from "node:fs";
import { MODEL_CHOICES } from "./model-rows.mjs";

const SCHEMA = JSON.parse(
  readFileSync(
    new URL("../../../../setup/src/signal_setup/data/settings/whiteboard.json", import.meta.url),
    "utf8",
  ),
);

// What whiteboard.example.toml holds; `RunTimes` has no example (its file is edited in place).
const DEFAULTS = {
  "display.name_match": "",
  "camera.index": 0,
  RunTimes: ["06:00"],
  "align.auto": true,
  "align.marker_check_s": 3600,
  "capture.blank_ms": 250,
  "camera.backend": "msmf",
  "watcher.enabled": true,
  "agent.enabled": true,
  "agent.model": "sonnet",
  "idle.auto": true,
  "agent.triage": true,
  "agent.triage_model": "haiku",
  "agent.verify_after_draw": true,
  "idle.empty_s": 10,
  "idle.ink_quiet_minutes": 10,
  "idle.locate": true,
  "idle.place": "",
  "idle.lat": 0,
  "idle.lon": 0,
  "watcher.dark_floor": 30,
};

// `--wb-settings odd`: past the slider, key missing from the file, not in the list, off the list.
const ODD_VALUES = {
  "idle.empty_s": 600,
  "align.marker_check_s": null,
  "camera.index": 6,
  "agent.model": "claude-sonnet-4-5",
};

/**
 * The whiteboard's settings rows, as the console server answers them.
 * @param {unknown} mode `--wb-settings`: "odd" for the edge-case values; anything else is normal.
 */
export function whiteboardSettings(mode) {
  const values = mode === "odd" ? { ...DEFAULTS, ...ODD_VALUES } : DEFAULTS;
  return SCHEMA.settings.map((setting) => ({
    id: setting.key,
    file: setting.file,
    group: "",
    value: values[setting.key],
    default: setting.key === "RunTimes" ? null : DEFAULTS[setting.key],
    type: setting.type,
    level: setting.level,
    description: setting.description,
    hint: setting.hint,
    min: setting.min ?? null,
    max: setting.max ?? null,
    // A model row has no list of its own: it gets every alias (setup's `_setting` does the same).
    choices: setting.choices ?? (setting.is_model ? MODEL_CHOICES : null),
    choices_from: null,
    unit: null,
    rerun: setting.rerun,
    recommended: setting.recommended ?? null,
    is_model: setting.is_model === true,
    is_placeholder: false,
  }));
}
