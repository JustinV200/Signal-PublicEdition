// Entry point of api/agents: the agent events' types and parsers, and the agent routes.
export { mayHoldRoomText, parseNeedsOwnerAt, parseRoomMark } from "./mark";
export type { RoomMark } from "./mark";
export {
  parseAgentEvent,
  parseAppearance,
  parseModelMenu,
  parseReplyFields,
  parseThrottledMode,
  parseTree,
  streamKeyOf,
} from "./parse";
export {
  answerApproval,
  APPEARANCE_PATH,
  clearAgent,
  getAppearance,
  restartAgent,
  saveAppearance,
  sendToAgent,
  setFullAuto,
  setThrottledMode,
  startMain,
} from "./requests";
export type { AgentSend } from "./requests";
export * from "./ownerStart";
export * from "./privateStart";
export {
  askSubagentModel,
  closeAgents,
  getCloseCheck,
  getModelMenu,
  markRead,
  noteOpened,
  setPinned,
  switchModel,
} from "./treeRequests";
export type { CloseCheck, CloseResult } from "./treeRequests";
export { cleanText, getTranscript, parseTranscript } from "./transcript";
export type { TranscriptAt, TranscriptEntry, TranscriptPage } from "./transcript";
export type {
  Activity,
  AgentEvent,
  AgentNode,
  AgentRole,
  AgentState,
  AgentTree,
  Appearance,
  Approval,
  ApprovalResolved,
  ModelGroup,
  ModelMenu,
  ModelOption,
  SwitchHow,
  SendMode,
  StreamRef,
  StreamText,
  SubagentNode,
  ThrottledChange,
  ThrottledMode,
} from "./types";
