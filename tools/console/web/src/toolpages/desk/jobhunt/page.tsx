// The job hunt page (ds5 2): the run's state with Run now and Stop run, the live run log, and the
// applications the runner has logged. `poll`: the frame re-reads the provider every 10 s.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { ApplicationsView } from "./ApplicationsView";
import { JobhuntAdvanced } from "./JobhuntAdvanced";
import { jobhuntTabWords } from "./jobhuntWords";
import { parseJobhuntView } from "./parse";

export default {
  tool: "jobhunt",
  name: "Job hunt",
  title: "Applications",
  tabWords: (data) => {
    const view = parseJobhuntView(data);
    return view ? jobhuntTabWords(view) : "";
  },
  View: ApplicationsView,
  Advanced: JobhuntAdvanced,
  empty: {
    label: "No applications yet",
    line: "The runner logs each application here after its first run.",
  },
  // The page's own run settings panel edits these; the frame's form leaves them out.
  ownsSettings: [
    "run.per_run",
    "run.field",
    "run.level",
    "run.sources",
    "run.locations",
    "run.roles",
    "scan.title_words",
    "scan.exclude_words",
    "scan.searches",
  ],
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
