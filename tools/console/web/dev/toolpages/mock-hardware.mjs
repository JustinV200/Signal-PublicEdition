// The mock's hardware tool pages (plan m2-u09): `GET /api/tools/audiohub/devices` (the device list
// the page reads on open and on Refresh only; each request prints one line so a screen check can
// count them), plus the hardware providers' `view` and `advanced` and their settings rows for the
// frame's page route (mock-toolpages.mjs delegates here).
// Flags: --hw-fleet many|only-this-pc|no-phone|phone-off|phone-error|error (mock-fleet.mjs)
//   --hw-devices normal|missing|bluetooth|error
//   missing: the saved speaker is not found (with the fallback); bluetooth: the Bluetooth hint;
//   error: the device read fails with the tool's words and fix.
//   --hw-voices normal|missing|empty|error|slow  the audio hub's voice list (the settings Select):
//   missing: the saved voice (bm_oldvoice) isn't in the list; empty: the voice file isn't
//   downloaded; error: the list read fails with the tool's words; slow: it answers after 4 s.
//   --hw-preview ok|down|old  what Preview answers (Voice playing, not running, or too old).
//   --hw-feed-rows N seeds N more voice feed rows (so the feed box scrolls on its own);
//   --hw-feed-every S adds a live heard row every S seconds (the `↓ N new` pill).
import { fleetAdvanced, fleetView } from "./mock-fleet.mjs";
import { getSleepMock } from "./mock-sleep.mjs";
import {
  audiohubSettings,
  DEVICES_ERROR,
  devicesReport,
  hardwareAdvanced,
  HARDWARE_NAMES,
  MOCK_VOICES,
} from "./hardware-data.mjs";
import { whiteboardSettings } from "./whiteboard-settings.mjs";

// A device list takes a moment (a process with a slow import): long enough for `reading…` to show.
const DEVICES_DELAY_MS = 600;
const DEVICES_PATH = "/api/tools/audiohub/devices";
const MISSING_SPEAKER = "my old headset";
const MISSING_VOICE = "bm_oldvoice";
const SLOW_VOICES_MS = 4000;
const PREVIEW_PATH = "/api/tools/audiohub/preview";
const VOICE_ID = /^[a-z]{2}_[a-z0-9]{1,30}$/;
// The words hub/preview.py answers with.
const PREVIEW_WORDS = {
  ok: (voice) => ({
    ok: true,
    words: `Playing ${voice} through Voice. If Voice is talking, it plays right after.`,
  }),
  down: () => ({
    ok: false,
    words: "Voice isn't running, so nothing played. Start voice, then press Preview again.",
  }),
  old: () => ({
    ok: false,
    words:
      "This Voice is too old to preview voices. Stop voice, then Start voice, and press Preview again.",
  }),
};
const VOICES_ERROR = {
  ok: false,
  error:
    "the voice list couldn't be read: audiohub voices exited 1: the voice file couldn't be read",
  fix: "Check that Voice is set up, then reopen this page.",
};
const NOT_DOWNLOADED =
  "Voice hasn't downloaded its voices yet. Start voice once, then reopen this page.";

/** The extra voice rows `--hw-feed-rows` and `--hw-feed-every` add (see the header). */
export function seedVoiceFeed(args, emit, newId) {
  const rows = Number(args["hw-feed-rows"] ?? 0);
  const base = Date.now() - 30 * 60_000;
  for (let i = 0; i < rows; i += 1) {
    const kind = i % 2 === 0 ? "heard" : "said";
    const text = kind === "heard" ? `play the album, number ${i}` : `Playing it now, number ${i}.`;
    emit("voice", { id: newId("v"), kind, text, at: new Date(base + i * 20_000).toISOString() });
  }
  const every = Number(args["hw-feed-every"] ?? 0);
  if (!(every > 0)) return;
  let count = 0;
  setInterval(() => {
    count += 1;
    const at = new Date().toISOString();
    emit("voice", { id: newId("v"), kind: "heard", text: `live phrase ${count}`, at });
  }, every * 1000);
}

/** `--hw-board-error-after S`: the board starts good, then the daemon answers badly after S seconds. */
export function scheduleBoardError(args, state, emit) {
  const seconds = Number(args["hw-board-error-after"]);
  if (!(seconds > 0)) return;
  setTimeout(() => {
    const error = "its daemon answered, but not with its status";
    state.board = { ...state.board, saves: [], error };
    emit("state", state);
  }, seconds * 1000);
}

/** The hardware mock, started from the mock's `args`. */
export function makeHardwareMock(args) {
  const mode = typeof args["hw-devices"] === "string" ? args["hw-devices"] : "normal";
  const voices = typeof args["hw-voices"] === "string" ? args["hw-voices"] : "normal";
  const preview = typeof args["hw-preview"] === "string" ? args["hw-preview"] : "ok";
  const settings = {
    audiohub: audiohubSettings(
      mode === "missing" ? MISSING_SPEAKER : "auto",
      voices === "missing" ? MISSING_VOICE : "bm_george",
    ),
    whiteboard: whiteboardSettings(args["wb-settings"]),
    sleepmode: getSleepMock(args).settings,
    fleet: [],
  };
  const saved = (id) => settings.audiohub.find((row) => row.id === id)?.value;

  return {
    /** The tools this mock serves a page for. */
    isHardware: (tool) => tool in HARDWARE_NAMES,
    /** The tool's live settings rows (a save changes them in place). */
    settings,
    /** The provider's `view` part: nothing for the SSE pages, the status for Sleep mode, the devices for Fleet. */
    view: (tool) => {
      if (tool === "fleet") return fleetView(args);
      return tool === "sleepmode" ? getSleepMock(args).view() : { ok: true, data: {} };
    },
    advanced: (tool) => {
      if (tool === "fleet") return fleetAdvanced();
      return tool === "sleepmode"
        ? getSleepMock(args).advanced()
        : { ok: true, data: hardwareAdvanced(tool) };
    },
    /** The provider's list for a settings Select, or null for a tool or source it hasn't. */
    async choices(tool, source) {
      if (tool !== "audiohub" || source !== "voices") return null;
      console.log("voices request");
      if (voices === "slow") await new Promise((resolve) => setTimeout(resolve, SLOW_VOICES_MS));
      if (voices === "error") return VOICES_ERROR;
      const isEmpty = voices === "empty";
      const options = isEmpty ? [] : MOCK_VOICES;
      const empty = isEmpty ? NOT_DOWNLOADED : "";
      return { ok: true, data: { options, missing: "not installed", empty } };
    },
    /** Handles the devices and preview routes; resolves false for any other path. */
    async handle(req, res, url, { json, readJson }) {
      if (url.pathname === PREVIEW_PATH && req.method === "POST") {
        const { voice } = await readJson(req);
        if (typeof voice !== "string" || !VOICE_ID.test(voice))
          return (json(res, 400, { error: "pick a voice from the list" }), true);
        console.log(`preview request ${voice}`);
        return (json(res, 200, PREVIEW_WORDS[preview](voice)), true);
      }
      if (url.pathname !== DEVICES_PATH || req.method !== "GET") return false;
      console.log("devices request");
      await new Promise((resolve) => setTimeout(resolve, DEVICES_DELAY_MS));
      if (mode === "error") return (json(res, 200, DEVICES_ERROR), true);
      const report = devicesReport(
        saved("audio.input_device"),
        saved("audio.output_device"),
        mode === "bluetooth",
      );
      json(res, 200, { ok: true, data: report });
      return true;
    },
  };
}
