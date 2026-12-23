// The usage tool's page (ds3 agents spec 2): the two plan windows and what runs
// against them. `poll`: the frame re-reads the provider's view every 10 s.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { parseUsageView } from "./parse";
import { UsageAdvanced } from "./UsageAdvanced";
import { UsageView } from "./UsageView";
import { usageTabWords } from "./usageWords";

export default {
  tool: "usage",
  name: "Usage",
  title: "Usage",
  tabWords: (data) => usageTabWords(parseUsageView(data)),
  View: UsageView,
  Advanced: UsageAdvanced,
  empty: {
    label: "No usage reading",
    line: "Usage comes from the claude /usage poll the console runs every 5 minutes, the agent stream and Claude Code's status line.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
