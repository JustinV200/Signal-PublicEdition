// The Sleep mode page (ds6 spec 3): whether the screens are dark and until when, what the last
// sleep did to each display and the RGB lights, and the two switches (Sleep now, Wake). `poll`:
// the frame re-reads `sleepmode status --json` every 10 s; the tab names the page only while
// asleep.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { SleepAdvanced } from "./SleepAdvanced";
import { SleepView } from "./SleepView";
import { sleepTabWords } from "./sleepWords";

export default {
  tool: "sleepmode",
  name: "Sleep mode",
  title: "Sleep mode",
  tabWords: sleepTabWords,
  View: SleepView,
  Advanced: SleepAdvanced,
  empty: {
    label: "Not used yet",
    line: "Press Sleep now, or ask Main for sleep mode, and what it did fills in here.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
