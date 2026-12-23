// The Scheduler's page (ds7): everything scheduled or waiting, from the scheduler, agent
// waits, tools with their own timers and setup's tasks. `poll`: the frame re-reads the
// provider's merged list every 10 s. Advanced holds the allowed commands and the caps.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { schedulerTabWords } from "./data/tabWords";
import { SchedulerAdvanced } from "./advanced/SchedulerAdvanced";
import { SchedulerView } from "./list/SchedulerView";

export default {
  tool: "scheduler",
  name: "Scheduler",
  title: "Scheduled and waiting",
  tabWords: (data) => schedulerTabWords(data),
  View: SchedulerView,
  Advanced: SchedulerAdvanced,
  empty: {
    label: "Nothing scheduled",
    line: 'Ask Main ("every weekday at 8 brief me") or press New.',
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
