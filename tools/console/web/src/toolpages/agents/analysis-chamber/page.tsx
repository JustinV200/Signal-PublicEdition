// The analysis chamber's page (ds3 agents spec 3): every analysis run and where it
// stands, in place of the old Tasks list entries. `poll`: the frame re-reads the
// provider's `analysis-chamber list` every 10 s.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { ChamberAdvanced } from "./ChamberAdvanced";
import { parseRuns } from "./parse";
import { RunsView } from "./RunsView";
import { chamberTabWords } from "./runWords";

export default {
  tool: "analysis-chamber",
  name: "Analysis chamber",
  title: "Runs",
  tabWords: (data) => chamberTabWords(parseRuns(data)),
  View: RunsView,
  Advanced: ChamberAdvanced,
  empty: { label: "No runs", line: "Ask Main for an analysis and it shows here." },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
