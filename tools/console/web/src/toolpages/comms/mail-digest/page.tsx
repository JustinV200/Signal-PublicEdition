// The mail digest tool's page (ds4 comms spec 3): when the last run ended and how it went, each
// account's window, what needs the owner, and Run now. `poll`: the frame re-reads the provider's
// view every 10 s; it only reads local files.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { DigestAdvanced } from "./DigestAdvanced";
import { DigestView } from "./DigestView";
import { digestTabWords } from "./digestWords";
import { parseDigest } from "./parse";

export default {
  tool: "mail-digest",
  name: "Mail digest",
  title: "Runs",
  tabWords: (data) => digestTabWords(parseDigest(data)),
  View: DigestView,
  Advanced: DigestAdvanced,
  empty: {
    label: "No run yet",
    line: "It runs every morning at 07:00 once its schedule step is done, or start one now.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
