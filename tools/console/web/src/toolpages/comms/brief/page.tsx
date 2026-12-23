// The brief tool's page (ds4 comms spec 5): the same catch-up brief a session gets on "brief me",
// readable here, plus the one thing only a surface that knows the owner saw it may do: mark it
// seen. `poll`: the frame re-reads the provider's view every 10 s; it only reads local files.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { BriefAdvanced } from "./BriefAdvanced";
import { BriefView } from "./BriefView";
import { briefTabWords } from "./briefWords";
import { parseBrief } from "./parse";

export default {
  tool: "brief",
  name: "Brief",
  title: "What you've missed",
  tabWords: (data) => briefTabWords(parseBrief(data)),
  View: BriefView,
  Advanced: BriefAdvanced,
  empty: {
    label: "Nothing new",
    line: "You're caught up. Sessions log here what you should hear about.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
