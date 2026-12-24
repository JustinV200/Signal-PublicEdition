// Canned data for the hardware tools' mock pages (mock-hardware.mjs): the audiohub device list in
// the shapes `audiohub devices --json` prints, each tool's registry facts and status words, and
// their settings rows (the audio hub's seven), as the console server
// would answer them. Mirrors console/server/tool_pages/hardware.
import { modelRow } from "./model-rows.mjs";

const MS_PER_HOUR = 3_600_000;

/** The hardware tools with a page here, by id. */
export const HARDWARE_NAMES = {
  audiohub: "Voice and music control",
  whiteboard: "Projector whiteboard",
  sleepmode: "Sleep mode",
  fleet: "Fleet",
};

export const HARDWARE_REGISTRY = {
  audiohub: { mcp: ["audiohub"], hooks: [], platform: "Windows", stateFolder: null },
  whiteboard: {
    mcp: ["whiteboard"],
    hooks: [],
    platform: "Windows",
    stateFolder: "tools/whiteboard/.state",
  },
  sleepmode: {
    mcp: ["sleepmode"],
    hooks: [],
    platform: "Windows",
    stateFolder: "tools/sleepmode/.state",
  },
  fleet: { mcp: [], hooks: [], platform: "Windows + Linux", stateFolder: "tools/fleet/.state" },
};

export const HARDWARE_HEALTH_WORDS = {
  audiohub: "Voice hub is running",
  whiteboard: "running",
  // Its check prints no summary line, so setup says `installed`.
  sleepmode: "installed",
  fleet: "Tailscale is ready",
};

const HEADSET = { index: 5, name: "Headset (AH-100)", hostapi: "Windows WASAPI" };
const HEADPHONES = { index: 6, name: "Headphones (AH-100)", hostapi: "Windows WASAPI" };
const flags = { default_input: false, default_output: false, hint: null };

// Listed under WASAPI first; the same endpoint also shows under MME (the page dedupes by name).
const DEVICES = [
  { ...HEADSET, kind: "in", ...flags, hint: "hands-free" },
  { ...HEADPHONES, kind: "out", ...flags, hint: "bluetooth" },
  {
    index: 1,
    name: "Microphone Array (Realtek)",
    hostapi: "Windows WASAPI",
    kind: "in",
    ...flags,
    default_input: true,
  },
  {
    index: 2,
    name: "Speakers (Realtek)",
    hostapi: "Windows WASAPI",
    kind: "out",
    ...flags,
    default_output: true,
  },
  { index: 12, name: "Headset (AH-100)", hostapi: "MME", kind: "in", ...flags },
  { index: 13, name: "Headphones (AH-100)", hostapi: "MME", kind: "out", ...flags },
];

/** What one saved spec resolves to: `auto`, a listed name (or part of one), or nothing. */
function configured(spec, kind) {
  const isAuto = spec === "auto";
  const wanted = kind === "input" ? "in" : "out";
  const match = DEVICES.find(
    (d) =>
      d.kind.includes(wanted) &&
      (isAuto ? d === DEVICES[0] || d === DEVICES[1] : d.name.includes(spec)),
  );
  const pick = (device) => ({ index: device.index, name: device.name, hostapi: device.hostapi });
  const fallback = kind === "input" ? HEADSET : HEADPHONES;
  if (!match) {
    return {
      spec,
      is_auto: false,
      resolved: null,
      system_default: false,
      error: `no ${kind} device matches "${spec}"`,
      fallback,
    };
  }
  return {
    spec,
    is_auto: isAuto,
    resolved: pick(match),
    system_default: false,
    error: null,
    fallback: null,
  };
}

/**
 * `audiohub devices --json` for the mock: the device list and what each saved spec resolves to.
 * @param {string} inputSpec The saved `audio.input_device`.
 * @param {string} outputSpec The saved `audio.output_device`.
 * @param {boolean} hasBluetoothHint `--hw-devices bluetooth`.
 */
export function devicesReport(inputSpec, outputSpec, hasBluetoothHint) {
  return {
    devices: DEVICES,
    configured: { input: configured(inputSpec, "input"), output: configured(outputSpec, "output") },
    bluetooth_hint: hasBluetoothHint,
  };
}

/** The failed part a `--hw-devices error` read answers with. */
export const DEVICES_ERROR = {
  ok: false,
  error:
    "the device list couldn't be read: audiohub devices exited 1: PortAudioError: Error querying device -1",
  fix: "Check that the audio service is running, then Refresh devices.",
};

const AUDIOHUB_FILE = "tools/audiohub/audiohub.toml";

function row(file, id, type, value, description, extra = {}) {
  return {
    id,
    file,
    group: "",
    value,
    default: value,
    type,
    level: "basic",
    description,
    hint: "",
    min: null,
    max: null,
    choices: null,
    choices_from: null,
    unit: null,
    is_placeholder: false,
    ...extra,
  };
}

/** What `audiohub voices --json` lists (13 voices, so the voice Select is a typeahead). */
export const MOCK_VOICES = [
  ["bf_emma", "Emma", "British English", "female"],
  ["bf_isabella", "Isabella", "British English", "female"],
  ["bm_george", "George", "British English", "male"],
  ["bm_lewis", "Lewis", "British English", "male"],
  ["af_heart", "Heart", "American English", "female"],
  ["af_bella", "Bella", "American English", "female"],
  ["af_nicole", "Nicole", "American English", "female"],
  ["am_adam", "Adam", "American English", "male"],
  ["am_michael", "Michael", "American English", "male"],
  ["ff_siwis", "Siwis", "French", "female"],
  ["fm_pierre", "Pierre", "French", "male"],
  ["jf_alpha", "Alpha", "Japanese", "female"],
  ["jm_kumo", "Kumo", "Japanese", "male"],
].map(([id, name, accent, gender]) => ({
  value: id,
  label: `${name}, ${gender} (${id})`,
  group: accent,
}));

/** The audio hub's seven settings rows (as its setup schema); the two device ones are the page's own. */
export function audiohubSettings(outputSpec, voice = "bm_george") {
  const advanced = { level: "advanced" };
  return [
    row(AUDIOHUB_FILE, "tts.voice", "str", voice, "The speaking voice", {
      choices_from: "audiohub/voices",
      hint: "a Kokoro voice id such as bm_george; on the Audio hub page, Preview plays the one picked",
    }),
    row(AUDIOHUB_FILE, "tts.speed", "float", 1.0, "Speaking speed", {
      min: 0.5,
      max: 2.0,
      unit: "times normal",
      hint: "1.0 is normal",
    }),
    row(AUDIOHUB_FILE, "ducking.level", "float", 0.3, "Music volume while Voice speaks", {
      min: 0,
      max: 1,
      unit: "of its volume",
      hint: "0 mutes the music, 1 leaves it as it is",
    }),
    row(AUDIOHUB_FILE, "wake.phrases", "list", ["hey claude", "claude"], "Wake phrases"),
    row(AUDIOHUB_FILE, "audio.input_device", "str", "auto", "Microphone", advanced),
    row(AUDIOHUB_FILE, "audio.output_device", "str", outputSpec, "Speaker or headset", advanced),
    modelRow(
      AUDIOHUB_FILE,
      "kernel.model",
      "sonnet",
      "Model that orders spoken notifications",
      "sonnet",
      "Sonnet recommended: it orders spoken notifications fast; Opus adds delay. Applies after the hub restarts.",
    ),
  ];
}

/** What a saved `RunTimes` re-runs: the step's title, as the frame's `reruns` words. */
export const SCHEDULE_RERUN_TITLE =
  "Morning keynotes and to-do list refresh at 06:00 (a Windows scheduled task; uses the optional life/ folder)";

/** The provider `advanced` JSON for a hardware tool. */
export function hardwareAdvanced(tool) {
  if (tool === "audiohub") {
    return {
      hub_log: "tools/console/.state/hub.log",
      config: AUDIOHUB_FILE,
      last_start: new Date(Date.now() - 2 * MS_PER_HOUR).toISOString(),
    };
  }
  return {
    saves_folder: "tools/whiteboard/.state/boards",
    daemon_log: "tools/whiteboard/.state/daemon.log",
  };
}
