// Public entry point of the setup wizard view (and the health lists, Add to
// Claude Code runner and its result line that Settings' CONSOLE and TOOLS
// groups share, the streamed-run log and hand-off the Updates card reuses,
// the picks read the shell mounts for the tour, and the Pick groups Settings
// groups its Tools list by).
export {
  checkCounts,
  consoleItem,
  HealthList,
  healthAction,
  healthCounts,
  healthLook,
  HealthFix,
  OFF_WORDS,
  shownHealth,
  toolItem,
  ToolHealthList,
} from "./health";
export { SetupView } from "./SetupView";
export { groupTools, PICK_GROUPS } from "./screens";
export { useSetupQuery } from "./useSetupQuery";
export { useSetupStatus } from "./useSetupStatus";
export type { SetupStatusQuery } from "./useSetupStatus";
export { buildScreens, openIndex, pageToKeep, resumeIndex, screenKey } from "./wizardScreens";
export { stripSections } from "./head";
export {
  changedValues,
  fieldHint,
  fieldKind,
  rangeWords,
  SettingChoice,
  valueText,
} from "./settings";
export {
  AddResult,
  ADD_TO_CLAUDE,
  ANOTHER_RUNNING,
  buttonLook,
  HandToClaude,
  handOffPrompt,
  hasRunFailed,
  OutputLog,
  useAddToClaude,
  useStreamRun,
} from "./run";
export type { AddToClaude, ButtonLook, SetupRun } from "./run";
