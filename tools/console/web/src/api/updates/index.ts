// Public entry point of the update button's api: reading the status, checking,
// the Hand to Claude prompt and the streamed apply and undo.
export { checkUpdates, getUpdatePrompt, getUpdates, parseUpdates, runUpdate } from "./updates";
export type { UpdateRun, UpdatesPayload, UpdateStateName } from "./updates";
