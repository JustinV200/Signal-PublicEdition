// Public entry point of the setup wizard's api: running setup CLI commands and
// reading their answers.
export { firstJson, jsonDocs, outputParts } from "./jsonDocs";
export type { OutputPart } from "./jsonDocs";
export {
  parseAutostart,
  parseAutoStops,
  parseHealth,
  parseMailSamples,
  parsePrereqs,
  parseSampleCount,
  parseSettings,
  parseTools,
  parseTour,
} from "./parse";
export { openSetupTerminal, runSetup, SetupBusyError, streamNdjson } from "./run";
export { getSetupStatus, refreshSetupStatus } from "./status";
export type { SetupStatus } from "./status";
export type {
  AutostartState,
  AutostartTask,
  AutoStop,
  HealthState,
  MailSample,
  MissingPrereq,
  SampleKind,
  SettingRow,
  SettingType,
  SetupRequest,
  SetupResult,
  SetupStep,
  SetupTool,
  StepKind,
  StepStatus,
  ToolHealth,
  TourSection,
} from "./types";
