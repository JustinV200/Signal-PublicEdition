// The Audio hub page (ds6 spec 1): Voice's state, its feed and the two device picks. `events`: the state row and feed read the shell's SSE state; the
// device list is read by the view itself, on open and on Refresh only. The page claims the two
// device settings, so the frame leaves them out of its forms. The voice setting is a Select
// from the frame, with a Preview button (VoicePreview) under it.
import type { ToolPage } from "../..";
import type { AdvancedData, EventsData, ListState } from "../../frame";
import { AudiohubAdvanced } from "./AudiohubAdvanced";
import { VoicePreview } from "./voice/VoicePreview";
import { VoiceView } from "./VoiceView";
import { voiceTabWords } from "./voiceWords";

export default {
  tool: "audiohub",
  name: "Audio hub",
  title: "Voice",
  tabWords: voiceTabWords,
  View: VoiceView,
  Advanced: AudiohubAdvanced,
  empty: { label: "Nothing heard yet", line: "When Voice hears or says something, it shows here." },
  refresh: "events",
  ownsSettings: ["audio.input_device", "audio.output_device"],
  settingExtras: { "tts.voice": VoicePreview },
} satisfies ToolPage<EventsData, ListState, AdvancedData>;
