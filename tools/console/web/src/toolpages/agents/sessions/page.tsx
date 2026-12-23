// The sessions page (ds3 agents spec 1): every manager and every task in one list.
// `events`: the view reads the shell's SSE agent tree, so it never polls; the provider's
// `view` only adds the details the tree drops (worktree, next step).
import type { ToolPage } from "../..";
import type { AdvancedData, EventsData, ListState } from "../../frame";
import { sessionsTabWords } from "./deriveTask";
import { SessionsAdvanced } from "./SessionsAdvanced";
import { SessionsView } from "./SessionsView";

export default {
  tool: "sessions",
  name: "Sessions",
  title: "Agents and tasks",
  tabWords: sessionsTabWords,
  View: SessionsView,
  Advanced: SessionsAdvanced,
  empty: {
    label: "No managers",
    line: "Main starts a manager for each job it's given. Ask it for something on Home.",
  },
  refresh: "events",
  // The worktree and next step come only from the provider's `view`.
  pollsView: true,
} satisfies ToolPage<EventsData, ListState, AdvancedData>;
